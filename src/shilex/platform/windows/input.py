"""Keyboard, mouse and window helpers for Windows (SendInput via ctypes).

Synchronous; call from worker threads. Text is sent as Unicode key events, so
any language (Hindi, emoji) types correctly whatever the keyboard layout.
"""

from __future__ import annotations

import ctypes
import sys
import time
from ctypes import wintypes

_KEYEVENTF_EXTENDEDKEY, _KEYEVENTF_KEYUP, _KEYEVENTF_UNICODE = 0x1, 0x2, 0x4
_MOUSEEVENTF_LEFTDOWN, _MOUSEEVENTF_LEFTUP = 0x2, 0x4
_INPUT_KEYBOARD = 1
_SW_RESTORE = 9
_VK_MENU = 0x12

# Key names the tools accept (same names as on macOS) -> Windows virtual-key codes.
VK: dict[str, int] = {
    **{chr(c): c for c in range(ord("0"), ord("9") + 1)},
    **{chr(c).lower(): c for c in range(ord("A"), ord("Z") + 1)},
    "return": 0x0D, "enter": 0x0D, "tab": 0x09, "space": 0x20, "backspace": 0x08,
    "delete": 0x08, "forwarddelete": 0x2E, "escape": 0x1B, "esc": 0x1B, "home": 0x24,
    "end": 0x23, "pageup": 0x21, "pagedown": 0x22, "left": 0x25, "up": 0x26, "right": 0x27,
    "down": 0x28, "f1": 0x70, "f2": 0x71, "f3": 0x72, "f4": 0x73, "f5": 0x74, "f6": 0x75,
    "-": 0xBD, "=": 0xBB, "[": 0xDB, "]": 0xDD, ";": 0xBA, "'": 0xDE, ",": 0xBC, ".": 0xBE,
    "/": 0xBF, "\\": 0xDC, "`": 0xC0,
}  # fmt: skip
# The model often uses Mac names; on Windows Cmd shortcuts are Ctrl shortcuts.
MODIFIERS = {"ctrl": 0x11, "control": 0x11, "cmd": 0x11, "command": 0x11, "shift": 0x10,
             "alt": 0x12, "option": 0x12, "win": 0x5B}  # fmt: skip
_EXTENDED = {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2E, 0x5B}


class _KeyboardInput(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]  # fmt: skip


class _MouseInput(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                ("dwExtraInfo", ctypes.c_size_t)]  # fmt: skip


class _InputUnion(ctypes.Union):
    _fields_ = [("ki", _KeyboardInput), ("mi", _MouseInput)]


class _Input(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _InputUnion)]


def parse_combo(combo: str) -> tuple[list[int], int]:
    """'cmd+shift+t' -> ([modifier vks], key vk). Raises ValueError for unknown keys."""
    parts = [p.strip().lower() for p in combo.replace(" ", "").split("+") if p.strip()]
    if not parts or parts[-1] not in VK:
        raise ValueError(f"unknown key {combo!r}")
    mods = []
    for name in parts[:-1]:
        if name not in MODIFIERS:
            raise ValueError(f"unknown modifier {name!r}")
        mods.append(MODIFIERS[name])
    return mods, VK[parts[-1]]


def _send(*events: _Input) -> None:
    if sys.platform != "win32":
        return
    array = (_Input * len(events))(*events)
    ctypes.windll.user32.SendInput(len(events), array, ctypes.sizeof(_Input))


def _key(vk: int, up: bool) -> _Input:
    flags = (_KEYEVENTF_KEYUP if up else 0) | (_KEYEVENTF_EXTENDEDKEY if vk in _EXTENDED else 0)
    return _Input(_INPUT_KEYBOARD, _InputUnion(ki=_KeyboardInput(vk, 0, flags, 0, 0)))


def press_combo(combo: str) -> None:
    mods, key = parse_combo(combo)
    _send(*[_key(m, False) for m in mods], _key(key, False), _key(key, True),
          *[_key(m, True) for m in reversed(mods)])  # fmt: skip


def utf16_units(text: str) -> list[int]:
    """Windows key events carry UTF-16 units (emoji are two of them)."""
    data = text.encode("utf-16-le")
    return [int.from_bytes(data[i : i + 2], "little") for i in range(0, len(data), 2)]


def type_unicode(text: str) -> None:
    units = utf16_units(text)
    for start in range(0, len(units), 16):
        events = []
        for code in units[start : start + 16]:
            for up in (False, True):
                flags = _KEYEVENTF_UNICODE | (_KEYEVENTF_KEYUP if up else 0)
                events.append(
                    _Input(_INPUT_KEYBOARD, _InputUnion(ki=_KeyboardInput(0, code, flags, 0, 0)))
                )
        _send(*events)
        time.sleep(0.02)


def click(x: float, y: float) -> None:
    """Move to a screen point (physical pixels), hover briefly, then left-click."""
    if sys.platform != "win32":
        return
    user32 = ctypes.windll.user32
    user32.SetCursorPos(int(x), int(y))
    time.sleep(0.15)
    for flag in (_MOUSEEVENTF_LEFTDOWN, _MOUSEEVENTF_LEFTUP):
        user32.mouse_event(flag, 0, 0, 0, 0)
        time.sleep(0.06)


def window_pid(hwnd: int) -> int:
    if sys.platform != "win32":
        return 0
    pid = wintypes.DWORD()
    ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(pid.value)


def foreground_window() -> int:
    if sys.platform != "win32":
        return 0
    return int(ctypes.windll.user32.GetForegroundWindow() or 0)


def main_window(pid: int) -> int:
    """The process's foreground window if it has it, else its first visible titled window."""
    if sys.platform != "win32":
        return 0
    front = foreground_window()
    if front and window_pid(front) == pid:
        return front
    user32 = ctypes.windll.user32
    found: list[int] = []
    callback_type = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

    def check(hwnd: int, _: int) -> bool:
        visible = user32.IsWindowVisible(hwnd) and user32.GetWindowTextLengthW(hwnd)
        if visible and window_pid(hwnd) == pid:
            found.append(int(hwnd))
            return False  # stop
        return True

    user32.EnumWindows(callback_type(check), 0)
    return found[0] if found else 0


def bring_to_front(hwnd: int) -> None:
    """Restore and focus a window. Windows only lets the foreground app hand focus
    over, so tap Alt first (the documented way to lift that lock for a moment)."""
    if sys.platform != "win32" or not hwnd:
        return
    user32 = ctypes.windll.user32
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, _SW_RESTORE)
    if foreground_window() == hwnd:
        return  # already in front: an Alt tap now would open its menu and eat the next key
    _send(_key(_VK_MENU, False), _key(_VK_MENU, True))
    user32.SetForegroundWindow(hwnd)
    time.sleep(0.25)
