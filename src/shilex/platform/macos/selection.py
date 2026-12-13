"""Read selected text from the frontmost macOS app via Accessibility."""

from __future__ import annotations

import logging
import os
from collections.abc import Iterable

from shilex.platform.macos import ax

log = logging.getLogger(__name__)
_PRIVATE_APPS = {"1password", "agilebits", "bitwarden", "keepass", "keychainaccess", "passwords"}


def read_selection(excluded_apps: Iterable[str]) -> str:
    from AppKit import NSWorkspace

    try:
        if not ax.is_trusted():
            return ""
        workspace = NSWorkspace.sharedWorkspace()
        app = workspace.frontmostApplication()
        if app is None:
            return ""
        pid = int(app.processIdentifier())
        identities = {str(app.localizedName() or "").casefold(),
                      str(app.bundleIdentifier() or "").casefold()}  # fmt: skip
        if pid == os.getpid() or identities.intersection(name.casefold() for name in excluded_apps):
            return ""
        if any(private in identity for private in _PRIVATE_APPS for identity in identities):
            return ""
        element = ax.attr(ax.app_element(pid), "AXFocusedUIElement")
        for _ in range(6):
            if element is None or ax.attr(element, "AXSubrole") == "AXSecureTextField":
                return ""
            selected = ax.attr(element, "AXSelectedText")
            if isinstance(selected, str) and selected.strip():
                current = workspace.frontmostApplication()
                if current is not None and int(current.processIdentifier()) == pid:
                    return selected[:4000].strip()
                return ""
            element = ax.attr(element, "AXParent")
    except Exception:
        log.debug("Could not read macOS text selection", exc_info=True)
    return ""
