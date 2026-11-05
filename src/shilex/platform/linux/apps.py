"""Installed and running applications on Linux.

Apps come from freedesktop ``.desktop`` files (the same list the app menu shows).
NOTE: CI-tested only so far; see docs/ROADMAP.md.
"""

from __future__ import annotations

import asyncio
import configparser
import os
import signal
import sys
from pathlib import Path

import psutil

from shilex.core.errors import PlatformError
from shilex.platform.base import AppInfo, RunningApp


def _app_dirs() -> list[Path]:
    data_home = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    data_dirs = (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")
    extra = [
        "/var/lib/flatpak/exports/share",
        str(Path.home() / ".local/share/flatpak/exports/share"),
    ]
    return [Path(d) / "applications" for d in [data_home, *data_dirs, *extra] if d]


def read_desktop_file(path: Path) -> AppInfo | None:
    """A launchable, visible app entry, or None."""
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        parser.read(path, encoding="utf-8")
    except (OSError, configparser.Error, UnicodeDecodeError):
        return None
    if not parser.has_section("Desktop Entry"):
        return None
    entry = parser["Desktop Entry"]
    hidden = entry.get("NoDisplay", "false") == "true" or entry.get("Hidden", "false") == "true"
    if entry.get("Type") != "Application" or hidden or not entry.get("Name"):
        return None
    return AppInfo(entry["Name"], path.name.removesuffix(".desktop"), str(path))


def _scan() -> list[AppInfo]:
    apps: dict[str, AppInfo] = {}
    for root in _app_dirs():  # earlier directories win (user's own entries first)
        if root.is_dir():
            for path in sorted(root.glob("*.desktop")):
                info = read_desktop_file(path)
                if info is not None:
                    apps.setdefault(info.identifier, info)
    return list(apps.values())


class LinuxAppCatalog:
    def __init__(self) -> None:
        self._apps: list[AppInfo] = []

    async def refresh(self) -> None:
        self._apps = await asyncio.to_thread(_scan)

    async def installed(self) -> list[AppInfo]:
        if not self._apps:
            await self.refresh()
        return list(self._apps)


class LinuxAppControl:
    async def launch(self, app: AppInfo) -> None:
        for cmd in (["gtk-launch", app.identifier], ["gio", "launch", app.path or ""]):
            try:
                proc = await asyncio.create_subprocess_exec(
                    *cmd, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL
                )
            except OSError:
                continue
            if await proc.wait() == 0:
                return
        raise PlatformError("launch failed", user_message=f"I couldn't open {app.name}.")

    async def running(self) -> list[RunningApp]:
        def _list() -> list[RunningApp]:
            if sys.platform == "win32":  # this module is Linux-only; keeps type checks happy
                return []
            uid = os.getuid()
            apps = []
            for proc in psutil.process_iter(["pid", "name", "exe", "uids", "terminal"]):
                info = proc.info
                if not info.get("exe") or info.get("terminal") or info["uids"].real != uid:
                    continue  # the user's own GUI processes only
                apps.append(RunningApp(str(info["name"]), str(info["exe"]), int(info["pid"])))
            return apps

        return await asyncio.to_thread(_list)

    async def quit(self, app: RunningApp) -> bool:
        try:
            os.kill(app.pid, signal.SIGTERM)  # polite: the app may ask to save
        except OSError:
            return False
        return True
