"""Windows permissions for the setup screen (CI-tested only).

Only the microphone needs the user's OK on Windows (Settings → Privacy &
security → Microphone). Screen capture and app control need no grant.
Never changes settings itself; it opens the right Settings page.
"""

from __future__ import annotations

import logging
import os
import sys

from shilex.branding import ASSISTANT_NAME
from shilex.platform.base import PermissionItem

log = logging.getLogger(__name__)

_CONSENT = r"Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore"


def _consent(path: str) -> str:
    """'Allow', 'Deny' or '' (not set) for one consent key."""
    if sys.platform != "win32":
        return ""
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
            value, _ = winreg.QueryValueEx(key, "Value")
    except OSError:
        return ""
    return str(value)


def mic_state() -> str:
    """'denied' when Windows blocks the mic for all apps or for desktop apps."""
    paths = (f"{_CONSENT}\\microphone", f"{_CONSENT}\\microphone\\NonPackaged")
    return "denied" if any(_consent(p) == "Deny" for p in paths) else "granted"


class WindowsPermissionGuide:
    def items(self) -> list[PermissionItem]:
        state = mic_state()
        return [
            PermissionItem(
                "microphone",
                "Microphone",
                f"So you can talk to {ASSISTANT_NAME}.",
                state,
                note="Turn on “Microphone access” and “Let desktop apps access your microphone”."
                if state != "granted"
                else "",
            )
        ]

    def request(self, permission_id: str) -> None:
        if permission_id != "microphone" or sys.platform != "win32":
            return
        try:
            os.startfile("ms-settings:privacy-microphone")  # noqa: S606
        except OSError:
            log.warning("could not open microphone settings", exc_info=True)
