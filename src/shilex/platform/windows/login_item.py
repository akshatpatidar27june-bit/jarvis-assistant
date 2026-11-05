"""Open the Windows app at sign-in (the per-user Run key in the registry).

Only for the installed app: from source, the "app" would be the Python
interpreter, which must never be registered to start at sign-in.
"""

from __future__ import annotations

import logging
import sys

from shilex.branding import APP_DISPLAY_NAME

log = logging.getLogger(__name__)

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def supported() -> bool:
    return sys.platform == "win32" and bool(getattr(sys, "frozen", False))


def command() -> str:
    return f'"{sys.executable}"'


def is_enabled() -> bool:
    if not supported() or sys.platform != "win32":
        return False
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            value, _ = winreg.QueryValueEx(key, APP_DISPLAY_NAME)
    except OSError:
        return False
    return str(value) == command()


def set_enabled(enabled: bool) -> str | None:
    """Add or remove the entry; returns a user-facing problem, or None."""
    if not supported() or sys.platform != "win32":
        return "Open at login works in the installed app only."
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            if enabled:
                winreg.SetValueEx(key, APP_DISPLAY_NAME, 0, winreg.REG_SZ, command())
            else:
                try:
                    winreg.DeleteValue(key, APP_DISPLAY_NAME)
                except FileNotFoundError:
                    pass
    except OSError as exc:
        log.warning("start-up entry change failed: %s", exc)
        return "Windows didn't allow that. Check Settings → Apps → Startup."
    log.info("open at login %s", "on" if enabled else "off")
    return None
