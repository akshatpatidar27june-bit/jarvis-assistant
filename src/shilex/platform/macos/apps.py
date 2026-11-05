"""Installed and running applications on macOS."""

from __future__ import annotations

import asyncio
import logging
import plistlib
import unicodedata
from pathlib import Path

from shilex.core.errors import PlatformError
from shilex.platform.base import AppInfo, RunningApp

log = logging.getLogger(__name__)

_SEARCH_ROOTS = (
    Path("/Applications"),
    Path("/Applications/Utilities"),
    Path("/System/Applications"),
    Path("/System/Applications/Utilities"),
    Path.home() / "Applications",
)
_EXTRA_BUNDLES = (Path("/System/Library/CoreServices/Finder.app"),)
_REGULAR_POLICY = 0  # NSApplicationActivationPolicyRegular: apps with a Dock icon


def _visible(text: str) -> str:
    """Drop invisible formatting characters (e.g. U+200E in some bundle names)."""
    return "".join(ch for ch in text if unicodedata.category(ch) != "Cf").strip()


def _read_bundle(app_path: Path) -> AppInfo | None:
    try:
        with (app_path / "Contents" / "Info.plist").open("rb") as fh:
            info = plistlib.load(fh)
    except (OSError, plistlib.InvalidFileException, ValueError):
        return None
    bundle_id = info.get("CFBundleIdentifier")
    if not isinstance(bundle_id, str):
        return None
    name = info.get("CFBundleDisplayName") or info.get("CFBundleName") or app_path.stem
    # Bundle names are sometimes abbreviated; the folder name is what users see.
    if len(app_path.stem) > len(str(name)):
        name = app_path.stem
    name = _visible(str(name))
    version = info.get("CFBundleShortVersionString")
    return AppInfo(name, bundle_id, str(app_path), str(version) if version else None)


def scan_applications(roots: tuple[Path, ...] = _SEARCH_ROOTS) -> list[AppInfo]:
    found: dict[str, AppInfo] = {}
    for extra in _EXTRA_BUNDLES:
        app = _read_bundle(extra) if extra.is_dir() else None
        if app is not None:
            found[app.identifier] = app
    for root in roots:
        if not root.is_dir():
            continue
        # Depth 2 covers vendor folders like "Adobe Premiere Pro 2026/…app".
        for candidate in [*root.glob("*.app"), *root.glob("*/*.app")]:
            app = _read_bundle(candidate)
            if app is not None and app.identifier not in found:
                found[app.identifier] = app
    return sorted(found.values(), key=lambda a: a.name.lower())


class MacAppCatalog:
    def __init__(self) -> None:
        self._apps: list[AppInfo] | None = None
        self._lock = asyncio.Lock()

    async def refresh(self) -> None:
        async with self._lock:
            self._apps = await asyncio.to_thread(scan_applications)
            log.info("indexed %d applications", len(self._apps))

    async def installed(self) -> list[AppInfo]:
        if self._apps is None:
            async with self._lock:  # many callers at once: only the first one scans
                if self._apps is None:
                    self._apps = await asyncio.to_thread(scan_applications)
                    log.info("indexed %d applications", len(self._apps))
        assert self._apps is not None
        return list(self._apps)


class MacAppControl:
    async def launch(self, app: AppInfo) -> None:
        args = ["open", "-b", app.identifier] if app.identifier else ["open", "-a", app.path or ""]
        proc = await asyncio.create_subprocess_exec(
            *args, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE
        )
        _, err = await proc.communicate()
        if proc.returncode != 0:
            raise PlatformError(
                f"open failed ({proc.returncode}): {err.decode(errors='replace')[:200]}",
                user_message=f"I couldn't open {app.name}.",
            )

    async def running(self) -> list[RunningApp]:
        return await asyncio.to_thread(_running_apps)

    async def quit(self, app: RunningApp) -> bool:
        return await asyncio.to_thread(_terminate, app.pid)


def _running_apps() -> list[RunningApp]:
    from AppKit import NSWorkspace

    result = []
    for app in NSWorkspace.sharedWorkspace().runningApplications():
        if app.activationPolicy() != _REGULAR_POLICY or app.isTerminated():
            continue
        if int(app.processIdentifier()) <= 0:
            continue  # still launching (e.g. a web app from the Dock); nothing to act on yet
        result.append(
            RunningApp(
                name=str(app.localizedName() or ""),
                identifier=str(app.bundleIdentifier() or ""),
                pid=int(app.processIdentifier()),
            )
        )
    return result


def _terminate(pid: int) -> bool:
    from AppKit import NSRunningApplication

    app = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
    if app is None:
        return False
    # terminate() is the polite path: the app may show its own save dialog.
    return bool(app.terminate())
