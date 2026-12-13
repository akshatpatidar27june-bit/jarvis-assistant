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
                _deliver_carbon_event(hotkey, 1)
            else:  # the message Windows posts on Ctrl+Shift+Space
                ctypes.windll.user32.PostThreadMessageW(hotkey._win_thread_id, 0x0312, 1, 0)
    finally:
        hotkey.stop()


def _deliver_carbon_event(hotkey, key_id):
    carbon = hotkey._mac["carbon"]
    event = ctypes.c_void_p()
    assert carbon.CreateEvent(None, int.from_bytes(b"keyb", "big"), 5, ctypes.c_double(0),
                              0, ctypes.byref(event)) == 0  # fmt: skip
    identity = (ctypes.c_uint32 * 2)(int.from_bytes(b"SHLX", "big"), key_id)
    try:
        assert carbon.SetEventParameter(event, int.from_bytes(b"----", "big"),
                                        int.from_bytes(b"hkid", "big"),
                                        ctypes.sizeof(identity), identity) == 0  # fmt: skip
        return hotkey._mac["callback"](None, event, None)
    finally:
        carbon.ReleaseEvent(event)


@pytest.mark.skipif(sys.platform != "darwin", reason="Carbon hotkey routing")
def test_mac_hotkeys_only_handle_their_own_event(qtbot):
    mic = GlobalHotkey()
    highlight = GlobalHotkey(mac_key=100, hotkey_id=2)
    try:
        assert mic.start() and highlight.start()
        assert _deliver_carbon_event(mic, 2) == -9874
        assert _deliver_carbon_event(highlight, 1) == -9874
        with qtbot.waitSignal(highlight.pressed, timeout=2000):
            assert _deliver_carbon_event(highlight, 2) == 0
    finally:
        highlight.stop()
        mic.stop()
