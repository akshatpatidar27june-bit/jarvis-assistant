"""A system-wide shortcut for the mic: ⌘⇧Space on macOS, Ctrl+Shift+Space on Windows.

Works while another app is in front. It uses each system's own hot-key
registration, which reports only this one key combination (it never sees other
typing), so no Accessibility or input-monitoring permission is needed:

* macOS: Carbon ``RegisterEventHotKey`` (handled on the main thread by Qt's
  Cocoa event loop).
* Windows: ``RegisterHotKey`` on a small thread with its own message loop.

If the combination is taken by another app, ``start`` returns False and the
window-only shortcut in Main.qml stays in charge.
"""

from __future__ import annotations

import ctypes
import logging
import sys
import threading
from typing import Any

from PySide6.QtCore import QObject, Signal

log = logging.getLogger(__name__)

LABEL = "⌘⇧Space" if sys.platform == "darwin" else "Ctrl+Shift+Space"
HIGHLIGHT_LABEL = "⌘⇧F8" if sys.platform == "darwin" else "Ctrl+Shift+F8"


class GlobalHotkey(QObject):
    pressed = Signal()  # emitted on the GUI thread (queued from the Windows thread)

    def __init__(
        self,
        parent: QObject | None = None,
        *,
        windows_key: int = 0x20,
        mac_key: int = 49,
        hotkey_id: int = 1,
        label: str = LABEL,
    ) -> None:
        super().__init__(parent)
        self._windows_key = windows_key
        self._mac_key = mac_key
        self._hotkey_id = hotkey_id
        self._label = label
        self._mac: dict[str, Any] = {}
        self._win_thread: threading.Thread | None = None
        self._win_thread_id = 0

    def start(self) -> bool:
        if self._mac or self._win_thread_id:
            return True  # already registered
        try:
            if sys.platform == "darwin":
                return self._start_mac()
            if sys.platform == "win32":
                return self._start_windows()
        except (OSError, AttributeError):
            log.warning("global shortcut unavailable", exc_info=True)
        return False

    def stop(self) -> None:
        if sys.platform == "darwin" and self._mac:
            carbon = self._mac["carbon"]
            if self._mac.get("ref"):
                carbon.UnregisterEventHotKey(self._mac["ref"])
            carbon.RemoveEventHandler(self._mac["handler"])
            self._mac.clear()
        if sys.platform == "win32" and self._win_thread_id:
            ctypes.windll.user32.PostThreadMessageW(self._win_thread_id, 0x0012, 0, 0)  # WM_QUIT
            self._win_thread_id = 0

    # -- macOS ---------------------------------------------------------------------------

    def _start_mac(self) -> bool:
        class EventTypeSpec(ctypes.Structure):
            _fields_ = [("eventClass", ctypes.c_uint32), ("eventKind", ctypes.c_uint32)]

        class EventHotKeyID(ctypes.Structure):
            _fields_ = [("signature", ctypes.c_uint32), ("id", ctypes.c_uint32)]

        carbon = ctypes.CDLL("/System/Library/Frameworks/Carbon.framework/Carbon")
        handler_type = ctypes.CFUNCTYPE(ctypes.c_int32, ctypes.c_void_p, ctypes.c_void_p,
                                        ctypes.c_void_p)  # fmt: skip
        carbon.GetApplicationEventTarget.restype = ctypes.c_void_p
        carbon.InstallEventHandler.argtypes = [
            ctypes.c_void_p, handler_type, ctypes.c_uint32, ctypes.POINTER(EventTypeSpec),
            ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p),
        ]  # fmt: skip
        carbon.RegisterEventHotKey.argtypes = [
            ctypes.c_uint32, ctypes.c_uint32, EventHotKeyID, ctypes.c_void_p, ctypes.c_uint32,
            ctypes.POINTER(ctypes.c_void_p),
        ]  # fmt: skip
        carbon.UnregisterEventHotKey.argtypes = [ctypes.c_void_p]
        carbon.RemoveEventHandler.argtypes = [ctypes.c_void_p]
        carbon.GetEventParameter.argtypes = [
            ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p,
            ctypes.c_uint32, ctypes.c_void_p, ctypes.POINTER(EventHotKeyID),
        ]  # fmt: skip
        signature = int.from_bytes(b"SHLX", "big")
        direct_object = int.from_bytes(b"----", "big")
        hotkey_type = int.from_bytes(b"hkid", "big")

        def on_hotkey(_call: Any, event: Any, _data: Any) -> int:
            key = EventHotKeyID()
            status = carbon.GetEventParameter(
                event, direct_object, hotkey_type, None, ctypes.sizeof(key), None, ctypes.byref(key)
            )
            if status or key.signature != signature or key.id != self._hotkey_id:
                return -9874  # eventNotHandledErr, so the next handler can see it
            self.pressed.emit()
            return 0

        callback = handler_type(on_hotkey)  # kept alive in self._mac
        target = carbon.GetApplicationEventTarget()
        spec = EventTypeSpec(int.from_bytes(b"keyb", "big"), 5)  # kEventHotKeyPressed
        handler_ref = ctypes.c_void_p()
        status = carbon.InstallEventHandler(
            target, callback, 1, ctypes.byref(spec), None, ctypes.byref(handler_ref)
        )
        if status != 0:
            log.warning("global shortcut: handler not installed (%s)", status)
            return False
        hotkey_ref = ctypes.c_void_p()
        cmd_shift = 0x0100 | 0x0200  # cmdKey | shiftKey
        status = carbon.RegisterEventHotKey(
            self._mac_key,
            cmd_shift,
            EventHotKeyID(signature, self._hotkey_id),
            target,
            0,
            ctypes.byref(hotkey_ref),
        )
        if status != 0:
            log.info("global shortcut %s is taken by another app (%s)", self._label, status)
            carbon.RemoveEventHandler(handler_ref)
            return False
        self._mac = {"carbon": carbon, "callback": callback, "ref": hotkey_ref,
                     "handler": handler_ref}  # fmt: skip
        log.info("global shortcut %s registered", self._label)
        return True

    # -- Windows -------------------------------------------------------------------------

    def _start_windows(self) -> bool:
        if sys.platform != "win32":
            return False
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        ready = threading.Event()
        result = {"ok": False}

        def loop() -> None:
            mods = 0x0002 | 0x0004 | 0x4000  # MOD_CONTROL | MOD_SHIFT | MOD_NOREPEAT
            result["ok"] = bool(user32.RegisterHotKey(None, 1, mods, self._windows_key))
            self._win_thread_id = threading.get_native_id()
            ready.set()
            if not result["ok"]:
                return
            msg = wintypes.MSG()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == 0x0312:  # WM_HOTKEY
                    self.pressed.emit()
            user32.UnregisterHotKey(None, 1)

        self._win_thread = threading.Thread(target=loop, name="global-hotkey", daemon=True)
        self._win_thread.start()
        ready.wait(2)
        if result["ok"]:
            log.info("global shortcut %s registered", self._label)
        else:
            log.info("global shortcut %s is taken by another app", self._label)
            self._win_thread_id = 0
        return result["ok"]
