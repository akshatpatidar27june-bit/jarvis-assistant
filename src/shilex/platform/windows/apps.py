"""Installed and running applications on Windows.

NOTE: written against documented Windows behaviour but not yet exercised on a
real Windows machine (only CI). See docs/ROADMAP.md.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from pathlib import Path

import psutil

from shilex.core.errors import PlatformError
from shilex.platform.base import AppInfo, RunningApp

log = logging.getLogger(__name__)

_SKIP_WORDS = ("uninstall", "readme", "help", "documentation", "release notes", "website")


def _start_menu_dirs() -> list[Path]:
    dirs = []
    for env in ("APPDATA", "PROGRAMDATA"):
        base = os.environ.get(env)
        if base:
            dirs.append(Path(base) / "Microsoft" / "Windows" / "Start Menu" / "Programs")
    return dirs


def _scan_shortcuts() -> dict[str, AppInfo]:
    apps: dict[str, AppInfo] = {}
    for root in _start_menu_dirs():
        if not root.is_dir():
            continue
        for lnk in root.rglob("*.lnk"):
            name = lnk.stem
            if any(word in name.lower() for word in _SKIP_WORDS):
                continue
            apps.setdefault(name.lower(), AppInfo(name, str(lnk), str(lnk)))
    return apps


def _scan_start_apps() -> dict[str, AppInfo]:
    """Store/UWP apps via Get-StartApps (name + AppUserModelID)."""
    import subprocess

    try:
        out = subprocess.run(
            ["powershell", "-NoProfile", "-Command", "Get-StartApps | ConvertTo-Json -Compress"],
            capture_output=True,
            text=True,
            timeout=15,
            check=True,
        ).stdout
        entries = json.loads(out or "[]")
    except (OSError, subprocess.SubprocessError, ValueError):
        log.warning("Get-StartApps unavailable")
        return {}
    if isinstance(entries, dict):
        entries = [entries]
    apps = {}
    for entry in entries:
        name, app_id = entry.get("Name"), entry.get("AppID")
        if name and app_id:
            apps[name.lower()] = AppInfo(name, f"aumid:{app_id}")
    return apps


def scan_applications() -> list[AppInfo]:
    merged = {**_scan_start_apps(), **_scan_shortcuts()}  # shortcuts win on name clash
    return sorted(merged.values(), key=lambda a: a.name.lower())


class WindowsAppCatalog:
    def __init__(self) -> None:
        self._apps: list[AppInfo] | None = None
        self._lock = asyncio.Lock()

    async def refresh(self) -> None:
        async with self._lock:
            self._apps = await asyncio.to_thread(scan_applications)

    async def installed(self) -> list[AppInfo]:
        if self._apps is None:
            async with self._lock:  # many callers at once: only the first one scans
                if self._apps is None:
                    self._apps = await asyncio.to_thread(scan_applications)
        assert self._apps is not None
        return list(self._apps)


class WindowsAppControl:
    async def launch(self, app: AppInfo) -> None:
        def _launch() -> None:
            if app.identifier.startswith("aumid:"):
                aumid = app.identifier.removeprefix("aumid:")
                os.startfile(f"shell:AppsFolder\\{aumid}")  # type: ignore[attr-defined,unused-ignore]  # noqa: S606
            else:
                os.startfile(app.path or app.identifier)  # type: ignore[attr-defined,unused-ignore]  # noqa: S606

        try:
            await asyncio.to_thread(_launch)
        except OSError as exc:
            raise PlatformError(str(exc), user_message=f"I couldn't open {app.name}.") from exc

    async def running(self) -> list[RunningApp]:
        def _list() -> list[RunningApp]:
            apps = []
            for proc in psutil.process_iter(["pid", "name", "exe"]):
                exe = proc.info.get("exe") or ""
                if "\\windows\\" in exe.lower() or not exe:
                    continue
                apps.append(RunningApp(Path(exe).stem, exe, int(proc.info["pid"])))
            return apps

        return await asyncio.to_thread(_list)

    async def quit(self, app: RunningApp) -> bool:
        # taskkill without /F sends WM_CLOSE so the app can prompt to save.
        proc = await asyncio.create_subprocess_exec(
            "taskkill",
            "/PID",
            str(app.pid),
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        return await proc.wait() == 0
