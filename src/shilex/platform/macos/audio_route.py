"""The default output device on macOS (Core Audio), and whether it is headphones."""

from __future__ import annotations

import ctypes
from typing import Any

from shilex.audio.route import OutputRoute, looks_like_headphones
from shilex.platform.macos.media import _Address, _coreaudio, _fourcc

_SYSTEM_OBJECT = 1
_TRANSPORTS = {"blue": "bluetooth", "blea": "bluetooth", "usb ": "usb", "bltn": "built-in"}


def _read(obj: int, selector: str, buffer: Any, scope: str = "glob") -> bool:
    address = _Address(_fourcc(selector), _fourcc(scope), 0)
    size = ctypes.c_uint32(ctypes.sizeof(buffer))
    status = _coreaudio().AudioObjectGetPropertyData(
        obj, ctypes.byref(address), 0, None, ctypes.byref(size), ctypes.byref(buffer)
    )
    return int(status) == 0


def _code(value: int) -> str:
    return value.to_bytes(4, "big").decode("latin-1")


def mute_input(muted: bool) -> bool:
    device = ctypes.c_uint32()
    if not _read(_SYSTEM_OBJECT, "dIn ", device) or not device.value:
        return False
    value = ctypes.c_uint32(int(muted))
    address = _Address(_fourcc("mute"), _fourcc("inpt"), 0)
    status = _coreaudio().AudioObjectSetPropertyData(
        device.value, ctypes.byref(address), 0, None, ctypes.sizeof(value), ctypes.byref(value)
    )
    actual = ctypes.c_uint32()
    return (
        status == 0 and _read(device.value, "mute", actual, "inpt") and actual.value == value.value
    )


def default_output() -> OutputRoute | None:
    device = ctypes.c_uint32()
    if not _read(_SYSTEM_OBJECT, "dOut", device) or not device.value:
        return None
    name = ctypes.create_string_buffer(256)
    if not _read(device.value, "name", name):
        return None
    transport, source = ctypes.c_uint32(), ctypes.c_uint32()
    kind = (
        _TRANSPORTS.get(_code(transport.value), "")
        if _read(device.value, "tran", transport)
        else ""
    )
    # The built-in output reports which socket is used: 'hdpn' = the headphone jack.
    jack = _read(device.value, "ssrc", source, "outp") and _code(source.value) == "hdpn"
    label = name.value.decode("utf-8", "replace")
    return OutputRoute(label, looks_like_headphones(label, kind, jack))
