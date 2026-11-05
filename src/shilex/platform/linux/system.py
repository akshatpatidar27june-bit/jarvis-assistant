"""Volume, URL opening and permission status on Linux (CI-tested only)."""

from __future__ import annotations

import asyncio
import re
import shutil

from shilex.core.errors import PlatformError
from shilex.platform.base import AppInfo, VolumeState
from shilex.safety.risk import Permission

_SINK = "@DEFAULT_SINK@"


async def _run(*cmd: str) -> str:
    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL
        )
    except OSError as exc:
        raise PlatformError(str(exc), user_message="I couldn't reach the audio system.") from exc
    out, _ = await proc.communicate()
    if proc.returncode != 0:
        raise PlatformError(f"{cmd[0]} failed", user_message="I couldn't change the volume.")
    return out.decode(errors="replace")


class LinuxVolumeControl:
    """pactl works on PulseAudio and on PipeWire (via pipewire-pulse)."""

    async def get(self) -> VolumeState:
        level = re.search(r"(\d+)%", await _run("pactl", "get-sink-volume", _SINK))
        muted = "yes" in await _run("pactl", "get-sink-mute", _SINK)
        return VolumeState(level=int(level.group(1)) if level else 0, muted=muted)

    async def set_level(self, level: int) -> None:
        level = max(0, min(100, int(level)))
        await _run("pactl", "set-sink-volume", _SINK, f"{level}%")
        if level > 0:
            await _run("pactl", "set-sink-mute", _SINK, "0")

    async def set_muted(self, muted: bool) -> None:
        await _run("pactl", "set-sink-mute", _SINK, "1" if muted else "0")


class LinuxUrlOpener:
    async def open(self, url: str, app: AppInfo | None = None) -> None:
        opener = shutil.which("xdg-open") or shutil.which("gio")
        if opener is None:
            raise PlatformError("no opener", user_message="I couldn't open that link.")
        args = [opener, "open", url] if opener.endswith("gio") else [opener, url]
        proc = await asyncio.create_subprocess_exec(
            *args, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL
        )
        if await proc.wait() != 0:
            raise PlatformError("open failed", user_message="I couldn't open that link.")


class LinuxPermissions:
    """Desktop Linux has no per-app grants for these (Wayland screen capture asks itself)."""

    def is_granted(self, permission: Permission) -> bool:
        return True

    def describe(self) -> dict[str, str]:
        return {"screen_recording": "not required", "accessibility": "not required"}
