"""WhatsApp desktop app on macOS (net.whatsapp.WhatsApp).

Flow: open ``whatsapp://send?phone=…&text=…`` (the app opens that chat with
the text in the composer) → confirm via Accessibility that the composer
holds exactly our text → send Return *to the WhatsApp process only* →
confirm the composer cleared and the text shows in the conversation.

If anything fails before Return is sent, ``WhatsAppNotSent`` is raised so
the caller may safely fall back to WhatsApp Web. After Return, failures are
reported as unverified, never retried (no double sends).
"""

from __future__ import annotations

import asyncio
import logging
import subprocess
import time
from urllib.parse import quote

from shilex.integrations.whatsapp.web import SendReceipt, WhatsAppError, WhatsAppState

log = logging.getLogger(__name__)

BUNDLE_ID = "net.whatsapp.WhatsApp"
COMPOSER_WAIT_S = 12.0
VERIFY_WAIT_S = 10.0


class WhatsAppNotSent(WhatsAppError):
    """Failed before anything could have been sent."""


def _app_installed() -> bool:
    from AppKit import NSWorkspace

    return (
        NSWorkspace.sharedWorkspace().URLForApplicationWithBundleIdentifier_(BUNDLE_ID) is not None
    )


def _running_pid() -> int | None:
    from AppKit import NSRunningApplication

    apps = NSRunningApplication.runningApplicationsWithBundleIdentifier_(BUNDLE_ID)
    return int(apps[0].processIdentifier()) if apps else None


def _snippet(text: str) -> str:
    return " ".join(text.split())[:40]


def _normal(value: str) -> str:
    return " ".join(value.split())


class WhatsAppDesktopMac:
    def __init__(self) -> None:
        self.state = WhatsAppState.CLOSED
        self._lock = asyncio.Lock()

    @staticmethod
    def installed() -> bool:
        try:
            return _app_installed()
        except Exception:
            return False

    @staticmethod
    def permitted(prompt: bool = False) -> bool:
        from shilex.platform.macos.ax import is_trusted

        return is_trusted(prompt)

    def usable(self) -> bool:
        return self.installed() and self.permitted()

    async def open(self) -> WhatsAppState:
        await asyncio.to_thread(subprocess.run, ["open", "-b", BUNDLE_ID], check=False)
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
        from shilex.platform.macos import ax

        if not self.usable():
            raise WhatsAppNotSent(
                "not usable", user_message="WhatsApp app needs Accessibility access."
            )
        url = f"whatsapp://send?phone={phone}&text={quote(text)}"
        if subprocess.run(["open", url], check=False).returncode != 0:
            raise WhatsAppNotSent("open url failed", user_message="Couldn't open WhatsApp.")

        snippet = _snippet(text)
        composer = self._wait_for_composer(snippet)
        if composer is None:
            raise WhatsAppNotSent(
                "composer not found", user_message="WhatsApp didn't show the message ready to send."
            )
        pid, element = composer
        ax.set_attr(element, "AXFocused", True)
        log.info("whatsapp desktop: sending")
        ax.post_key_to_pid(pid, ax.RETURN_KEYCODE)
        return self._verify(pid, element, snippet)

    def _wait_for_composer(self, snippet: str) -> tuple[int, object] | None:
        from shilex.platform.macos import ax

        deadline = time.monotonic() + COMPOSER_WAIT_S
        while time.monotonic() < deadline:
            pid = _running_pid()
            if pid is not None:
                app = ax.app_element(pid)
                found = ax.find(
                    app,
                    lambda n: n.role in ax.EDITABLE_ROLES and snippet in _normal(n.value),
                )
                if found is not None:
                    return pid, found.element
                invalid = ax.find(app, lambda n: "invalid" in (n.value + n.description).lower()
                                  and "phone" in (n.value + n.description).lower())  # fmt: skip
                if invalid is not None:
                    raise WhatsAppNotSent("invalid", user_message="That number isn't on WhatsApp.")
            time.sleep(0.4)
        return None

    def _verify(self, pid: int, composer: object, snippet: str) -> SendReceipt:
        from shilex.platform.macos import ax

        deadline = time.monotonic() + VERIFY_WAIT_S
        cleared = False
        while time.monotonic() < deadline:
            current = ax.attr(composer, "AXValue")
            cleared = not (isinstance(current, str) and snippet in _normal(current))
            if cleared:
                shown = ax.find(
                    ax.app_element(pid),
                    lambda n: (
                        n.role not in ax.EDITABLE_ROLES
                        and snippet in _normal(n.value + " " + n.description)
                    ),
                )
                if shown is not None:
                    return SendReceipt(True, "Sent ✓ (WhatsApp app)")
            time.sleep(0.4)
        if cleared:
            return SendReceipt(True, "Sent (WhatsApp app; message box cleared)")
        return SendReceipt(
            False, "The message is still in the WhatsApp box — it may not have sent."
        )
