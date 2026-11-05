"""Plain-text clipboard for the core thread (Qt's clipboard is GUI-thread only).

macOS: pbpaste / pbcopy (UTF-8). Windows: the Win32 clipboard API (CF_UNICODETEXT).
Linux: wl-paste / xclip when installed. Synchronous: call via asyncio.to_thread.
Only used when the user asks; nothing watches the clipboard.
"""

from __future__ import annotations

import ctypes
import os
import shutil
import subprocess
import sys
from typing import Any

_UTF8 = {**os.environ, "LANG": "en_US.UTF-8", "LC_ALL": "en_US.UTF-8"}
_CF_UNICODETEXT, _GMEM_MOVEABLE = 13, 0x0002


class ClipboardError(Exception):
    pass


def get_text() -> str:
    if sys.platform == "darwin":
        done = subprocess.run(["pbpaste"], capture_output=True, timeout=5, env=_UTF8, check=False)
        return done.stdout.decode("utf-8", errors="replace")
    if sys.platform == "win32":
        return _win_get()
    for cmd in (["wl-paste", "--no-newline"], ["xclip", "-selection", "clipboard", "-o"]):
        if shutil.which(cmd[0]):
            done = subprocess.run(cmd, capture_output=True, timeout=5, check=False)
            return done.stdout.decode("utf-8", errors="replace")
    raise ClipboardError("no clipboard tool")


def set_text(text: str) -> None:
    if sys.platform == "darwin":
        subprocess.run(["pbcopy"], input=text.encode(), timeout=5, env=_UTF8, check=True)
        return
    if sys.platform == "win32":
        _win_set(text)
        return
    for cmd in (["wl-copy"], ["xclip", "-selection", "clipboard"]):
        if shutil.which(cmd[0]):
            subprocess.run(cmd, input=text.encode(), timeout=5, check=True)
            return
    raise ClipboardError("no clipboard tool")


def _win_api() -> tuple[Any, Any]:
    if sys.platform != "win32":
        raise ClipboardError("Windows only")
    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
    user32.GetClipboardData.restype = ctypes.c_void_p
    user32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalAlloc.restype = ctypes.c_void_p
    return user32, kernel32


def _win_get() -> str:
    user32, kernel32 = _win_api()
    if not user32.OpenClipboard(None):
        raise ClipboardError("clipboard busy")
    try:
        handle = user32.GetClipboardData(_CF_UNICODETEXT)
        if not handle:
            return ""
        pointer = kernel32.GlobalLock(handle)
        try:
            return ctypes.wstring_at(pointer) if pointer else ""
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


def _win_set(text: str) -> None:
    user32, kernel32 = _win_api()
    data = text.encode("utf-16-le") + b"\x00\x00"
    handle = kernel32.GlobalAlloc(_GMEM_MOVEABLE, len(data))
    pointer = kernel32.GlobalLock(handle)
    ctypes.memmove(pointer, data, len(data))
    kernel32.GlobalUnlock(handle)
    if not user32.OpenClipboard(None):
        raise ClipboardError("clipboard busy")
    try:
        user32.EmptyClipboard()
        if not user32.SetClipboardData(_CF_UNICODETEXT, handle):
            raise ClipboardError("couldn't set the clipboard")
    finally:
        user32.CloseClipboard()
