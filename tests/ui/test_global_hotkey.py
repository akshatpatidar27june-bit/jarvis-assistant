"""System-wide mic shortcut: real registration with the OS (macOS / Windows only)."""

from __future__ import annotations

import ctypes
import sys

import pytest

from shilex.ui.global_hotkey import GlobalHotkey

pytestmark = pytest.mark.skipif(
    sys.platform not in ("darwin", "win32"), reason="system hot keys: macOS and Windows"
)


def test_registers_refuses_a_duplicate_and_can_register_again(qapp):
    first = GlobalHotkey()
    assert first.start() and first.start()  # a second start on the same object is a no-op
    taken = GlobalHotkey()
    assert taken.start() is False  # the combination is in use: fall back, don't crash
    first.stop()
    taken.stop()
    again = GlobalHotkey()
    assert again.start()
    again.stop()


def test_a_hotkey_press_reaches_the_app(qtbot):
    hotkey = GlobalHotkey()
    assert hotkey.start()
    try:
        with qtbot.waitSignal(hotkey.pressed, timeout=2000):
            if sys.platform == "darwin":
                hotkey._mac["callback"](None, None, None)  # what Carbon calls on ⌘⇧Space
            else:  # the message Windows posts on Ctrl+Shift+Space
                ctypes.windll.user32.PostThreadMessageW(hotkey._win_thread_id, 0x0312, 1, 0)
    finally:
        hotkey.stop()
