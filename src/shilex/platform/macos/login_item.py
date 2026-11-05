"""Open the Mac app at login (Apple's SMAppService; macOS 13+).

Only for the packaged app: from source, the "app" would be the Python
interpreter, which must never be registered as a login item.
"""

from __future__ import annotations

import logging
import sys

log = logging.getLogger(__name__)

_ENABLED = 1  # SMAppServiceStatusEnabled


def supported() -> bool:
    return sys.platform == "darwin" and bool(getattr(sys, "frozen", False))


def is_enabled() -> bool:
    if not supported():
        return False
    from ServiceManagement import SMAppService

    return int(SMAppService.mainAppService().status()) == _ENABLED


def set_enabled(enabled: bool) -> str | None:
    """Register or unregister; returns a user-facing problem, or None."""
    if not supported():
        return "Open at login works in the installed Mac app only."
    from ServiceManagement import SMAppService

    service = SMAppService.mainAppService()
    if enabled == (int(service.status()) == _ENABLED):
        return None
    if enabled:
        ok, error = service.registerAndReturnError_(None)
    else:
        ok, error = service.unregisterAndReturnError_(None)
    if not ok:
        log.warning("login item change failed: %s", error)
        return "macOS didn't allow that. Check System Settings → General → Login Items."
    log.info("open at login %s", "on" if enabled else "off")
    return None
