"""Find and read the user's documents: PDF, Word, PowerPoint, web pages and text.

* Searching looks only in Desktop, Documents and Downloads (and their OneDrive
  copies on Windows), by file name.
* Reading is limited to the user's home folder, never hidden folders, Library /
  AppData, or key and password files.
* Secrets inside a document (API keys, tokens, ``password: …``, private keys)
  are blanked before the text goes anywhere. Nothing is ever changed or moved;
  a document can be opened in its usual app for the user to see.

Synchronous; call via asyncio.to_thread.
"""

from __future__ import annotations

import html
import os
import re
import subprocess
import sys
import zipfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from shilex.tools.builtin.clipboard import SECRET_RE

SUPPORTED = (".pdf", ".docx", ".pptx", ".txt", ".md", ".csv", ".json", ".html", ".htm")
MAX_BYTES = 50_000_000
MAX_PDF_PAGES = 400
MAX_SCAN = 40_000
MAX_DEPTH = 6
_BLOCKED_DIRS = {"library", "appdata", "node_modules", "__pycache__", "venv", ".venv"}
# Apps and other packages look like folders but are one item to the user: never search inside.
_PACKAGES = (".app", ".bundle", ".framework", ".photoslibrary", ".pkg", ".plugin", ".xcodeproj")
_BLOCKED_SUFFIXES = {".pem", ".key", ".p12", ".pfx", ".kdbx", ".keychain", ".env", ".ovpn"}
_BLOCKED_NAMES = re.compile(
    r"^(id_(rsa|dsa|ecdsa|ed25519)(\.pub)?|\.env.*|credentials\.[a-z]+)$", re.I
)


class FileProblem(Exception):
    """A plain-words reason a file can't be found or read."""


@dataclass(frozen=True)
class FoundFile:
    path: Path
    folder: str  # "Desktop" | "Documents" | "Downloads"
    size: int
    modified: datetime

    def describe(self) -> str:
        size = f"{self.size / 1e6:.1f} MB" if self.size >= 1e6 else f"{self.size // 1000 + 1} KB"
        return f"{self.path.name} ({self.folder}, {size}, {self.modified:%d %b %Y})"


def search_roots(home: Path | None = None) -> dict[str, list[Path]]:
    home = home or Path.home()
    roots: dict[str, list[Path]] = {}
    for name in ("Desktop", "Documents", "Downloads"):
        candidates = [home / name, home / "OneDrive" / name]
        roots[name] = [p for p in candidates if p.is_dir()]
    return roots


def problem_with(path: Path, home: Path | None = None) -> str:
    """Why this path mustn't be read ("" if it may)."""
    home = (home or Path.home()).resolve()
    try:
        resolved = path.expanduser().resolve()
        relative = resolved.relative_to(home)
    except (OSError, ValueError):
        return "I can only read files in your own folders."
    parts = relative.parts
    if any(p.startswith(".") or p.lower() in _BLOCKED_DIRS or p.lower().endswith(_PACKAGES)
           for p in parts[:-1]) or parts[-1].startswith("."):  # fmt: skip
        return "That's in a hidden or system folder, which I don't read."
    if resolved.suffix.lower() in _BLOCKED_SUFFIXES or _BLOCKED_NAMES.match(resolved.name):
        return "That looks like a key or password file, which I don't read."
    if resolved.suffix.lower() not in SUPPORTED:
        return "I can read PDF, Word, PowerPoint, text, Markdown, CSV, JSON and web pages."
    return ""


def find(
    query: str, folder: str = "any", home: Path | None = None, limit: int = 10
) -> list[FoundFile]:
    """Files whose name contains every word of ``query``, newest first."""
    words = [w for w in re.split(r"[\s_\-.]+", query.lower()) if w]
    roots = search_roots(home)
    wanted = [folder.title()] if folder.title() in roots else list(roots)
    found: list[FoundFile] = []
    scanned = 0
    for name in wanted:
        for root in roots[name]:
            stack = [(root, 0)]
            while stack and scanned < MAX_SCAN:
                current, depth = stack.pop()
                try:
                    entries = list(current.iterdir())
                except OSError:
                    continue
                for entry in entries:
                    scanned += 1
                    if entry.name.startswith(".") or entry.name.lower() in _BLOCKED_DIRS:
                        continue
                    if entry.is_dir():
                        if depth < MAX_DEPTH and not entry.name.lower().endswith(_PACKAGES):
                            stack.append((entry, depth + 1))
                        continue
                    lowered = entry.name.lower()
                    if lowered.endswith(SUPPORTED) and all(w in lowered for w in words):
                        if problem_with(entry, home):
                            continue
                        stat = entry.stat()
                        found.append(FoundFile(entry, name, stat.st_size,
                                               datetime.fromtimestamp(stat.st_mtime)))  # fmt: skip
    found.sort(key=lambda f: f.modified, reverse=True)
    return found[:limit]


def open_document(path: Path) -> None:
    """Show a document in its usual app (Preview, Word…). Same limits as reading."""
    problem = problem_with(path)
    if problem:
        raise FileProblem(problem)
    if not path.is_file():
        raise FileProblem(f"I can't find {path.name} any more.")
    if sys.platform == "win32":
        os.startfile(path)  # type: ignore[attr-defined,unused-ignore]  # noqa: S606
    else:
        opener = "open" if sys.platform == "darwin" else "xdg-open"
        if subprocess.run([opener, str(path)], capture_output=True, timeout=15).returncode:
            raise FileProblem(f"{path.name} wouldn't open.")


# -- reading ---------------------------------------------------------------------------


def _xml_text(xml: str, paragraph_tags: str) -> str:
    xml = re.sub(paragraph_tags, "\n", xml)
    return html.unescape(re.sub(r"<[^>]+>", "", xml))


def _docx(path: Path) -> str:
    with zipfile.ZipFile(path) as archive:
        xml = archive.read("word/document.xml").decode("utf-8", errors="replace")
    return _xml_text(xml, r"</w:p>|<w:br/>|<w:tab/>")


def _pptx(path: Path) -> str:
    with zipfile.ZipFile(path) as archive:
        slides = sorted(
            (n for n in archive.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)),
            key=lambda n: int(re.findall(r"\d+", n)[0]),
        )
        parts = []
        for number, name in enumerate(slides, 1):
            xml = archive.read(name).decode("utf-8", errors="replace")
            parts.append(f"[Slide {number}]\n" + _xml_text(xml, r"</a:p>"))
    return "\n".join(parts)


def _pdf(path: Path) -> str:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(path)
        if reader.is_encrypted and not reader.decrypt(""):
            raise FileProblem("That PDF is password-protected.")
        pages = reader.pages[:MAX_PDF_PAGES]
        text = "\n".join(f"[Page {i}]\n{p.extract_text() or ''}" for i, p in enumerate(pages, 1))
    except (PdfReadError, ValueError, KeyError) as exc:
        raise FileProblem("That PDF couldn't be read.") from exc
    if len(text.replace("[Page", "").split()) < 5 * len(pages):
        raise FileProblem("That PDF is scanned images, with no text I can read.")
    return text


def read_text(path: Path, home: Path | None = None) -> str:
    """The document's text, with secrets blanked. Raises FileProblem with a reason."""
    path = path.expanduser()
    problem = problem_with(path, home)
    if problem:
        raise FileProblem(problem)
    if not path.is_file():
        raise FileProblem(f"I couldn't find {path.name}.")
    if path.stat().st_size > MAX_BYTES:
        raise FileProblem("That file is too big for me (over 50 MB).")
    suffix = path.suffix.lower()
    try:
        if suffix == ".pdf":
            text = _pdf(path)
        elif suffix == ".docx":
            text = _docx(path)
        elif suffix == ".pptx":
            text = _pptx(path)
        elif suffix in (".html", ".htm"):
            raw = path.read_text(encoding="utf-8", errors="replace")
            raw = re.sub(r"(?is)<(script|style)\b.*?</\1>", "", raw)
            text = html.unescape(re.sub(r"<[^>]+>", " ", raw))
        else:
            text = path.read_text(encoding="utf-8", errors="replace")
    except (OSError, zipfile.BadZipFile, KeyError) as exc:
        raise FileProblem(f"I couldn't open {path.name}.") from exc
    text = re.sub(r"[ \t]+", " ", re.sub(r"\n{3,}", "\n\n", text)).strip()
    if not text:
        raise FileProblem(f"{path.name} has no text in it.")
    return SECRET_RE.sub("[hidden]", text)
