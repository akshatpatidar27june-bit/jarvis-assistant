"""Read the focused Windows control's text selection through UI Automation."""

from __future__ import annotations

import logging
from collections.abc import Iterable

from shilex.platform.windows import input as win_input
from shilex.platform.windows.ui_control import _app_for, uia_for_thread

log = logging.getLogger(__name__)
LIMIT = 4000
_TEXT_PATTERN = 10014
_PRIVATE_APPS = frozenset(
    {"1password.exe", "bitwarden.exe", "keepass.exe", "keepassxc.exe", "credentialuibroker.exe"}
)


def read_selection(excluded_apps: Iterable[str]) -> str:
    foreground = win_input.foreground_window()
    app = _app_for(win_input.window_pid(foreground)) if foreground else None
    blocked = _PRIVATE_APPS | {name.casefold() for name in excluded_apps}
    if app is None or app.bundle_id in blocked or app.name.casefold() in blocked:
        return ""
    try:
        mod, uia = uia_for_thread()
        element = uia.GetFocusedElement()
        for _ in range(6):
            if not element or element.CurrentProcessId != app.pid or element.CurrentIsPassword:
                break
            pattern = element.GetCurrentPattern(_TEXT_PATTERN)
            if pattern:
                ranges = pattern.QueryInterface(mod.IUIAutomationTextPattern).GetSelection()
                if not ranges or ranges.Length == 0:
                    return ""
                parts = []
                remaining = LIMIT
                for i in range(min(ranges.Length, 10)):
                    selected = str(ranges.GetElement(i).GetText(remaining) or "")
                    parts.append(selected)
                    remaining -= len(selected)
                    if remaining <= 0:
                        break
                if foreground != win_input.foreground_window():
                    return ""
                return "\n".join(parts)[:LIMIT].strip()
            element = uia.RawViewWalker.GetParentElement(element)
    except Exception:
        log.debug("The focused control did not expose selected text", exc_info=True)
    return ""
