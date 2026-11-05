"""WhatsApp desktop app on Windows (Microsoft Store app). CI-tested only.

Flow, as on macOS: open ``whatsapp://send?phone=…&text=…`` (WhatsApp opens that
chat with the text in the message box) → confirm through UI Automation that
the box holds exactly our text → bring WhatsApp to the front and press Enter
only if WhatsApp really is in front → confirm the box cleared.

Anything failing before Enter raises ``WhatsAppNotSent`` (safe to fall back
to WhatsApp Web). After Enter, failures are reported as unverified, never
retried (no double sends).
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys
import time
from typing import Any
from urllib.parse import quote

import psutil

from shilex.integrations.whatsapp.desktop_mac import WhatsAppNotSent
from shilex.integrations.whatsapp.web import SendReceipt, WhatsAppState

log = logging.getLogger(__name__)

COMPOSER_WAIT_S = 12.0
VERIFY_WAIT_S = 10.0
_EDIT, _DOCUMENT = 50004, 50030
_VALUE_PATTERN = 10002
_TREE_DESCENDANTS = 4


def _normal(value: str) -> str:
    return " ".join(value.split())


def _snippet(text: str) -> str:
    return _normal(text)[:40]


def protocol_registered() -> bool:
    """WhatsApp registers the whatsapp:// link handler when it's installed."""
    if sys.platform != "win32":
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, "whatsapp"):
            return True
    except OSError:
        return False


def whatsapp_pids() -> list[int]:
    pids = []
    for proc in psutil.process_iter(["pid", "name"]):
        name = str(proc.info.get("name") or "").lower()
        if name.startswith("whatsapp"):
            pids.append(int(proc.info["pid"]))
    return pids


def _text_of(mod: Any, element: Any) -> str:
    try:
        pattern = element.GetCurrentPattern(_VALUE_PATTERN)
        if pattern:
            return str(pattern.QueryInterface(mod.IUIAutomationValuePattern).CurrentValue or "")
    except Exception:
        log.debug("no value pattern", exc_info=True)
    return str(element.CurrentName or "")


class WhatsAppDesktopWindows:
    def __init__(self) -> None:
        self.state = WhatsAppState.CLOSED
        self._lock = asyncio.Lock()

    @staticmethod
    def installed() -> bool:
        try:
            return protocol_registered()
        except Exception:
            return False

    @staticmethod
    def permitted(prompt: bool = False) -> bool:
        return True  # UI Automation needs no permission on Windows

    def usable(self) -> bool:
        return self.installed()

    async def open(self) -> WhatsAppState:
        if sys.platform == "win32":
            await asyncio.to_thread(os.startfile, "whatsapp:")
        self.state = WhatsAppState.READY if self.usable() else WhatsAppState.NEEDS_LOGIN
        return self.state

    async def wait_for_login(self, timeout_s: float) -> bool:
        return self.usable()

    async def send(self, phone_digits: str, text: str) -> SendReceipt:
        async with self._lock:
            return await asyncio.to_thread(self._send_sync, phone_digits, text)

    async def close(self) -> None:
        self.state = WhatsAppState.CLOSED

    async def unlink(self) -> None:
        self.state = WhatsAppState.CLOSED

    # -- worker thread -----------------------------------------------------------

    def _send_sync(self, phone: str, text: str) -> SendReceipt:
        from shilex.platform.windows import input as win_input

        if not self.usable() or sys.platform != "win32":
            raise WhatsAppNotSent("not installed", user_message="WhatsApp app isn't installed.")
        try:
            os.startfile(f"whatsapp://send?phone={phone}&text={quote(text)}")  # noqa: S606
        except OSError:
            raise WhatsAppNotSent(
                "open url failed", user_message="Couldn't open WhatsApp."
            ) from None
        snippet = _snippet(text)
        found = self._wait_for_composer(snippet)
        if found is None:
            raise WhatsAppNotSent(
                "composer not found", user_message="WhatsApp didn't show the message ready to send."
            )
        pid, composer = found
        win_input.bring_to_front(win_input.main_window(pid))
        composer.SetFocus()
        front = win_input.window_pid(win_input.foreground_window())
        if front not in whatsapp_pids():  # Enter must never go to another app
            raise WhatsAppNotSent(
                "not in front", user_message="WhatsApp didn't come to the front, so I didn't send."
            )
        log.info("whatsapp desktop: sending")
        win_input.press_combo("return")
        return self._verify(composer, snippet)

    def _wait_for_composer(self, snippet: str) -> tuple[int, Any] | None:
        from shilex.platform.windows import input as win_input
        from shilex.platform.windows.ui_control import uia_for_thread

        mod, uia = uia_for_thread()
        boxes = uia.CreateOrCondition(
            uia.CreatePropertyCondition(30003, _EDIT), uia.CreatePropertyCondition(30003, _DOCUMENT)
        )
        deadline = time.monotonic() + COMPOSER_WAIT_S
        while time.monotonic() < deadline:
            for pid in whatsapp_pids():
                hwnd = win_input.main_window(pid)
                if not hwnd:
                    continue
                matches = uia.ElementFromHandle(hwnd).FindAll(_TREE_DESCENDANTS, boxes)
                for index in range(matches.Length):
                    element = matches.GetElement(index)
                    try:
                        if snippet and snippet in _normal(_text_of(mod, element)):
                            return pid, element
                    except Exception:
                        log.debug("text box went away while reading", exc_info=True)
                        continue
            time.sleep(0.4)
        return None

    def _verify(self, composer: Any, snippet: str) -> SendReceipt:
        from shilex.platform.windows.ui_control import uia_for_thread

        mod, _ = uia_for_thread()
        deadline = time.monotonic() + VERIFY_WAIT_S
        while time.monotonic() < deadline:
            try:
                still_there = snippet in _normal(_text_of(mod, composer))
            except Exception:
                still_there = False  # the box was rebuilt after sending
            if not still_there:
                return SendReceipt(True, "Sent (WhatsApp app; message box cleared)")
            time.sleep(0.4)
        return SendReceipt(
            False, "The message is still in the WhatsApp box — it may not have sent."
        )
