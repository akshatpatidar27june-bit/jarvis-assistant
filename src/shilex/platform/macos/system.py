"""Volume, URL opening and permission status on macOS."""

from __future__ import annotations

import asyncio

from shilex.core.errors import PlatformError
from shilex.platform.base import AppInfo, VolumeState
from shilex.safety.risk import Permission


async def _osascript(script: str) -> str:
    proc = await asyncio.create_subprocess_exec(
        "osascript",
        "-e",
        script,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    out, err = await proc.communicate()
    if proc.returncode != 0:
        raise PlatformError(
            f"osascript failed: {err.decode(errors='replace')[:200]}",
            user_message="The system didn't accept that change.",
        )
    return out.decode().strip()


class MacVolumeControl:
    async def get(self) -> VolumeState:
        raw = await _osascript(
            "set s to get volume settings\n"
            'return (output volume of s as text) & "," & (output muted of s as text)'
        )
        level_text, _, muted_text = raw.partition(",")
        try:
            level = int(level_text)
        except ValueError:  # "missing value" when no output device supports volume
            raise PlatformError(
                f"unexpected volume reply {raw!r}",
                user_message="This output device doesn't support volume control.",
            ) from None
        return VolumeState(level=level, muted=muted_text.strip() == "true")

    async def set_level(self, level: int) -> None:
        level = max(0, min(100, int(level)))
        await _osascript(f"set volume output volume {level}")
        if level > 0:
            await _osascript("set volume output muted false")

    async def set_muted(self, muted: bool) -> None:
        await _osascript(f"set volume output muted {'true' if muted else 'false'}")


class MacUrlOpener:
    async def open(self, url: str, app: AppInfo | None = None) -> None:
        target = ["-a", app.path] if app is not None and app.path else []
        proc = await asyncio.create_subprocess_exec("open", *target, url)
        if await proc.wait() != 0:
            raise PlatformError("open url failed", user_message="I couldn't open that link.")


class MacPermissions:
    """Reads TCC grant state without triggering permission prompts."""

    def is_granted(self, permission: Permission) -> bool:
        if permission is Permission.SCREEN_CAPTURE:
            from Quartz import CGPreflightScreenCaptureAccess

            return bool(CGPreflightScreenCaptureAccess())
        if permission is Permission.ACCESSIBILITY:
            from ApplicationServices import AXIsProcessTrusted

            return bool(AXIsProcessTrusted())
        return True

    def describe(self) -> dict[str, str]:
        return {
            "screen_recording": "granted"
            if self.is_granted(Permission.SCREEN_CAPTURE)
            else "not granted",
            "accessibility": "granted"
            if self.is_granted(Permission.ACCESSIBILITY)
            else "not granted",
        }
