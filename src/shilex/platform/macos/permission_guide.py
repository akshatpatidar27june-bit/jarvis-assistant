"""macOS permissions for the setup screen: status, the system prompt, or the
exact System Settings page when macOS won't ask again. Never changes settings
itself; the user always clicks Allow."""

from __future__ import annotations

import logging
import subprocess

from shilex.branding import ASSISTANT_NAME
from shilex.platform.base import PermissionItem

log = logging.getLogger(__name__)

_SETTINGS = "x-apple.systempreferences:com.apple.preference.security?Privacy_{}"
_PAGES = {"microphone": "Microphone", "screen": "ScreenCapture", "accessibility": "Accessibility"}
# AVAuthorizationStatus
_NOT_DETERMINED, _AUTHORIZED = 0, 3


def _mic_status() -> int:
    from AVFoundation import AVCaptureDevice, AVMediaTypeAudio

    return int(AVCaptureDevice.authorizationStatusForMediaType_(AVMediaTypeAudio))


def _screen_ok() -> bool:
    from Quartz import CGPreflightScreenCaptureAccess

    return bool(CGPreflightScreenCaptureAccess())


def _accessibility_ok() -> bool:
    from ApplicationServices import AXIsProcessTrusted

    return bool(AXIsProcessTrusted())


class MacPermissionGuide:
    def __init__(self) -> None:
        self._asked: set[str] = set()  # prompts shown this run (macOS shows each once)

    def items(self) -> list[PermissionItem]:
        name = ASSISTANT_NAME
        mic = _mic_status()
        mic_state = (
            "granted" if mic == _AUTHORIZED else "missing" if mic == _NOT_DETERMINED else "denied"
        )
        screen = "granted" if _screen_ok() else "missing"
        access = "granted" if _accessibility_ok() else "missing"
        return [
            PermissionItem("microphone", "Microphone", f"So you can talk to {name}.", mic_state),
            PermissionItem(
                "screen",
                "Screen Recording",
                f"So {name} can look at your screen when you ask.",
                screen,
                note=f"After allowing, quit and reopen {name}."
                if screen != "granted" and "screen" in self._asked
                else "",
            ),
            PermissionItem(
                "accessibility",
                "Accessibility",
                f"So {name} can click, type and send WhatsApp messages for you.",
                access,
            ),
        ]

    def request(self, permission_id: str) -> None:
        first_time = permission_id not in self._asked
        self._asked.add(permission_id)
        try:
            if permission_id == "microphone" and _mic_status() == _NOT_DETERMINED:
                from AVFoundation import AVCaptureDevice, AVMediaTypeAudio

                AVCaptureDevice.requestAccessForMediaType_completionHandler_(
                    AVMediaTypeAudio, lambda granted: log.info("microphone: %s", granted)
                )
                return
            if permission_id == "screen" and first_time and not _screen_ok():
                from Quartz import CGRequestScreenCaptureAccess

                CGRequestScreenCaptureAccess()  # shows the prompt once, then settings
                return
            if permission_id == "accessibility" and first_time and not _accessibility_ok():
                import ApplicationServices as AS

                AS.AXIsProcessTrustedWithOptions({AS.kAXTrustedCheckOptionPrompt: True})
                return
        except Exception:
            log.exception("permission prompt failed for %s", permission_id)
        page = _PAGES.get(permission_id)
        if page:
            subprocess.run(["open", _SETTINGS.format(page)], check=False)
