"""Volume, URL opening and permission status on Windows (CI-tested only)."""

from __future__ import annotations

import asyncio
import os
from collections.abc import Callable
from typing import Any, TypeVar

from shilex.core.errors import PlatformError
from shilex.platform.base import AppInfo, VolumeState
from shilex.platform.windows.com import ensure_com
from shilex.safety.risk import Permission

T = TypeVar("T")


def _with_endpoint(fn: Callable[[Any], T], *, input_device: bool = False) -> T:
    """Run ``fn(IAudioEndpointVolume)`` with COM initialised on this thread."""
    from pycaw.pycaw import AudioUtilities, IAudioEndpointVolume

    ensure_com()
    try:
        device = AudioUtilities.GetMicrophone() if input_device else AudioUtilities.GetSpeakers()
        endpoint = getattr(device, "EndpointVolume", None)
        if endpoint is None:  # older pycaw API
            from ctypes import POINTER, cast

            from comtypes import CLSCTX_ALL

            interface = device.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
            endpoint = cast(interface, POINTER(IAudioEndpointVolume))
        return fn(endpoint)
    except Exception as exc:  # OSError or COMError (e.g. no speakers connected)
        raise PlatformError(str(exc), user_message="I couldn't reach the audio device.") from exc


def mute_input(muted: bool) -> bool:
    def change(endpoint: Any) -> bool:
        endpoint.SetMute(int(muted), None)
        return bool(endpoint.GetMute()) == muted

    return _with_endpoint(change, input_device=True)


class WindowsVolumeControl:
    async def get(self) -> VolumeState:
        def read(ep: Any) -> VolumeState:
            return VolumeState(
                level=round(ep.GetMasterVolumeLevelScalar() * 100), muted=bool(ep.GetMute())
            )

        return await asyncio.to_thread(_with_endpoint, read)

    async def set_level(self, level: int) -> None:
        scalar = max(0, min(100, int(level))) / 100

        def write(ep: Any) -> None:
            ep.SetMasterVolumeLevelScalar(scalar, None)
            if scalar > 0:
                ep.SetMute(0, None)

        await asyncio.to_thread(_with_endpoint, write)

    async def set_muted(self, muted: bool) -> None:
        await asyncio.to_thread(_with_endpoint, lambda ep: ep.SetMute(1 if muted else 0, None))


class WindowsUrlOpener:
    async def open(self, url: str, app: AppInfo | None = None) -> None:
        try:
            await asyncio.to_thread(os.startfile, url)  # type: ignore[attr-defined,unused-ignore]
        except OSError as exc:
            raise PlatformError(str(exc), user_message="I couldn't open that link.") from exc


class WindowsPermissions:
    """Windows has no TCC-style grants for screen capture or UI Automation."""

    def is_granted(self, permission: Permission) -> bool:
        return True

    def describe(self) -> dict[str, str]:
        return {"screen_recording": "not required", "accessibility": "not required"}
