"""On-demand workspace organization with explicit folders and exact move previews."""

from __future__ import annotations

import asyncio
import logging
import os
import re
import shutil
import subprocess
from datetime import datetime
from itertools import islice
from pathlib import Path

from pydantic import BaseModel, Field, TypeAdapter, ValidationError

from shilex.ai.events import UserNotice
from shilex.core.events import EventBus
from shilex.personal.files import FileProblem, read_text
from shilex.personal.todos import TodoList, View
from shilex.safety.confirmation import ConfirmationPreview, PreviewField
from shilex.safety.risk import RiskLevel
from shilex.storage.repositories import MetaStore
from shilex.tools.builtin.clipboard import SECRET_RE, looks_secret
from shilex.tools.context import ToolContext
from shilex.tools.spec import ToolResult, ToolSpec

_SCREENSHOTS = {".png", ".jpg", ".jpeg", ".webp"}
_BLOCKED = {"appdata", "library", "windows", "node_modules"}
_SCAN_LIMIT = 3000
_FOLDERS = TypeAdapter(list[str])
log = logging.getLogger(__name__)


class FolderArgs(BaseModel):
    folders: list[str] = Field(default_factory=list, max_length=6)


class InspectArgs(BaseModel):
    path: str = Field(min_length=1, max_length=1024)


class MoveArgs(InspectArgs):
    folder: str = Field(min_length=1, max_length=1024)
    name: str = Field(min_length=1, max_length=120)


class MovePlan(MoveArgs):
    fingerprint: tuple[int, int, int, int]


def _checked(raw: str) -> Path:
    home = Path.home().resolve()
    path = Path(raw).expanduser()
    if not path.is_absolute() or ".." in path.parts:
        raise FileProblem("Choose an absolute path in your home folder.")
    path = path.resolve()
    if not path.is_relative_to(home) or path == home:
        raise FileProblem("Choose a specific folder or file in your home folder.")
    if any(
        part.startswith(".") or part.casefold() in _BLOCKED for part in path.relative_to(home).parts
    ):
        raise FileProblem("Hidden and system folders are excluded.")
    return path


def _file(raw: str) -> Path:
    if Path(raw).expanduser().is_symlink():
        raise FileProblem("Choose a file directly, without a symbolic link.")
    path = _checked(raw)
    if path.suffix.lower() not in _SCREENSHOTS | {".pdf"} or not path.is_file():
        raise FileProblem("Choose an existing screenshot or PDF.")
    return path


def _inspect(raw: str) -> dict[str, str]:
    path = _file(raw)
    date = datetime.fromtimestamp(path.stat().st_mtime).strftime("%Y-%m-%d")
    category = "Screenshots"
    body = ""
    method = "file date"
    if path.suffix.lower() == ".pdf":
        category = "Documents"
        try:
            body, method = read_text(path), "PDF text"
        except FileProblem:
            pass
    elif (ocr := shutil.which("tesseract")) and path.stat().st_size <= 15_000_000:
        try:
            result = subprocess.run([ocr, str(path), "stdout"], capture_output=True, timeout=8)
            if result.returncode == 0 and result.stdout.strip():
                body, method = result.stdout[:4000].decode(errors="replace"), "local OCR"
        except (OSError, subprocess.TimeoutExpired):
            pass
    first_line = next((line.strip() for line in body.splitlines()
                       if line.strip() and not line.startswith("[Page ")), "")  # fmt: skip
    title = (
        ""
        if looks_secret(first_line)
        else re.sub(r"[^\w -]+", "", SECRET_RE.sub("", first_line))[:65].strip(" -")
    )
    folder = path.parent / category
    return {
        "source": str(path),
        "suggested_name": f"{title or category.removesuffix('s')}-{date}{path.suffix.lower()}",
        "suggested_folder": str(
            folder if folder.is_dir() and not folder.is_symlink() else path.parent
        ),
        "inspected_using": method,
    }


def _directories(folders: list[str]) -> list[Path]:
    result = list(dict.fromkeys(_checked(folder) for folder in folders))
    if any(not item.is_dir() for item in result):
        raise FileProblem("Each selected folder must already exist.")
    return result


def _recent(
    folders: list[str], start: float, organizer_only: bool, limit: int = 25
) -> list[tuple[float, str]]:
    recent: list[tuple[float, str]] = []
    for folder in _directories(folders):
        for item in islice(folder.iterdir(), _SCAN_LIMIT):
            if item.name.startswith(".") or item.is_symlink():
                continue
            if organizer_only and item.suffix.lower() not in _SCREENSHOTS | {".pdf"}:
                continue
            try:
                stat = item.stat()
                if item.is_file() and stat.st_mtime >= start:
                    recent.append((stat.st_mtime, str(item)))
            except OSError:
                continue
    return sorted(recent, reverse=True)[:limit]


def _fingerprint(path: Path) -> tuple[int, int, int, int]:
    stat = path.stat()
    return stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns


def _prepare(args: MoveArgs) -> MovePlan:
    source = _file(args.path)
    folder = _directories([args.folder])[0]
    name = args.name.strip()
    if (
        not name
        or name.startswith(".")
        or name.endswith(".")
        or re.search(r'[<>:"/\\|?*\x00-\x1f]', name)
        or Path(name).suffix.lower() != source.suffix.lower()
        or Path(name).is_reserved()
    ):
        raise FileProblem("Choose a valid file name with the same extension.")
    target = folder / name
    if os.path.lexists(target):
        raise FileProblem("That destination already exists. Choose a different name.")
    fingerprint = _fingerprint(source)
    if folder.stat().st_dev != fingerprint[0]:
        raise FileProblem("Choose a destination on the same drive.")
    return MovePlan(path=str(source), folder=str(folder), name=name, fingerprint=fingerprint)


def _move(args: MovePlan) -> None:
    current = _prepare(args)
    if current != args:
        raise FileProblem("The source or destination changed. Request a new preview.")
    source, target = Path(args.path), Path(args.folder) / args.name
    # Creating the destination as a hard link fails atomically if it already exists.
    os.link(source, target, follow_symlinks=False)
    try:
        if _fingerprint(source) != args.fingerprint or _fingerprint(target) != args.fingerprint:
            raise FileProblem("The source changed. Request a new preview.")
        source.unlink()
    except (OSError, FileProblem):
        target.unlink()
        raise


class OrganizerWatch:
    """Opt-in local polling of selected folders, with no automatic moves."""

    def __init__(self, bus: EventBus, meta: MetaStore) -> None:
        self._bus, self._meta = bus, meta
        self.folders: list[str] = []
        self._task: asyncio.Task[None] | None = None

    def start(self) -> None:
        saved = self._meta.get_sync("organizer_folders")
        if saved:
            try:
                self.folders = _FOLDERS.validate_json(saved)[:6]
            except ValidationError:
                log.warning("Ignoring invalid organizer folders")
        self._restart()

    def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            self._task = None

    def configure(self, folders: list[str]) -> None:
        self._meta.set_sync("organizer_folders", _FOLDERS.dump_json(folders).decode())
        self.folders = folders
        self._restart()

    def _restart(self) -> None:
        self.stop()
        if self.folders:
            self._task = asyncio.create_task(self._watch(self.folders.copy()))

    async def _watch(self, folders: list[str]) -> None:
        previous: set[str] | None = None
        while True:
            try:
                recent = await asyncio.to_thread(
                    _recent, folders, 0, True, len(folders) * _SCAN_LIMIT
                )
                snapshot = {path for _, path in recent}
                if previous is not None and (added := snapshot - previous):
                    self._bus.publish(UserNotice(
                        level="info", code="organizer_new_files",
                        message=f"{len(added)} screenshot or PDF file(s) are ready to review.",
                    ))  # fmt: skip
                previous = snapshot
            except (FileProblem, OSError):
                log.debug("Couldn't scan an organizer folder", exc_info=True)
                previous = None
            await asyncio.sleep(30)


def workspace_file_tools(todos: TodoList, watcher: OrganizerWatch) -> list[ToolSpec]:
    async def scan(args: FolderArgs, ctx: ToolContext) -> ToolResult:
        folders = args.folders or watcher.folders
        if not folders:
            return ToolResult.failure("needs_clarification", "Which folders should I check?")
        try:
            entries = await asyncio.to_thread(_recent, folders, 0, True)
        except (FileProblem, OSError) as exc:
            return ToolResult.failure("file_error", str(exc))
        return ToolResult.success(f"Found {len(entries)} recent files.",
                                  files=[path for _, path in entries])  # fmt: skip

    async def watch(args: FolderArgs, ctx: ToolContext) -> ToolResult:
        try:
            checked = await asyncio.to_thread(_directories, args.folders)
            watcher.configure([str(folder) for folder in checked])
        except (FileProblem, OSError) as exc:
            return ToolResult.failure("file_error", str(exc))
        return ToolResult.success(f"Watching {len(checked)} folder(s).", folders=watcher.folders)

    async def inspect(args: InspectArgs, ctx: ToolContext) -> ToolResult:
        try:
            proposal = await asyncio.to_thread(_inspect, args.path)
        except (FileProblem, OSError) as exc:
            return ToolResult.failure("file_error", str(exc))
        return ToolResult.success("Review this proposed file name and folder.", **proposal)

    async def prepare(args: MoveArgs, ctx: ToolContext) -> MovePlan | ToolResult:
        try:
            return await asyncio.to_thread(_prepare, args)
        except (FileProblem, OSError) as exc:
            return ToolResult.failure("file_error", str(exc))

    async def move(args: MovePlan, ctx: ToolContext) -> ToolResult:
        try:
            await asyncio.to_thread(_move, args)
        except (FileProblem, OSError) as exc:
            return ToolResult.failure("file_error", str(exc))
        return ToolResult.success(
            f"Moved {Path(args.path).name} to {Path(args.folder) / args.name}."
        )

    async def wrap_up(args: FolderArgs, ctx: ToolContext) -> ToolResult:
        now = ctx.clock.now()
        midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
        try:
            folders = args.folders or watcher.folders
            entries = await asyncio.to_thread(_recent, folders, midnight.timestamp(), False)
        except (FileProblem, OSError) as exc:
            return ToolResult.failure("file_error", str(exc))
        completed = await todos.completed_since(midnight)
        open_tasks = await todos.in_view(View.OPEN, limit=5)
        return ToolResult.success(
            f"Today you finished {len(completed)} task(s). "
            f"I found {len(entries)} recently modified file(s) in the selected folders.",
            completed=[task.title for task in completed],
            modified_files=[path for _, path in entries],
            pick_up_tomorrow=[task.title for task in open_tasks],
        )

    def preview(args: MovePlan) -> ConfirmationPreview:
        return ConfirmationPreview(
            title="Move file",
            fields=(PreviewField(label="From", value=args.path),
                    PreviewField(label="To", value=str(Path(args.folder) / args.name))),
        )  # fmt: skip

    return [
        ToolSpec("workspace.watch", "watch_organizer_folders", "Watch organizer folders",
                 "Watch only folders explicitly selected by the user. Empty list stops watching.",
                 FolderArgs, watch, RiskLevel.LOCAL_CHANGE),
        ToolSpec("workspace.scan", "scan_organizer_folders", "Find screenshots and PDFs",
                 "List recent screenshots and PDFs from folders the user explicitly selected.",
                 FolderArgs, scan, RiskLevel.READ_ONLY),
        ToolSpec("workspace.inspect_file", "suggest_file_organization", "Suggest file organization",
                 "Suggest a file name and folder for a user-selected screenshot or PDF.",
                 InspectArgs, inspect, RiskLevel.READ_ONLY),
        ToolSpec("workspace.move", "move_organized_file", "Move organized file",
                 "Move a screenshot or PDF only after the user requests the exact move. "
                 "Show the old and new paths for approval before changing anything.",
                 MoveArgs, move, RiskLevel.DESTRUCTIVE, prepare=prepare, preview=preview),
        ToolSpec("workspace.wrap_up", "wrap_up_today", "Summarize today's work",
                 "When asked, summarize today's completed tasks, changes in user-selected folders, "
                 "and a short list of open tasks for tomorrow. Ask which folders if needed.",
                 FolderArgs, wrap_up, RiskLevel.READ_ONLY),
    ]  # fmt: skip
