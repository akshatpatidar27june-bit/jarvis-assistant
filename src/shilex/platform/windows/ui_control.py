"""Computer control on Windows through UI Automation (UIA), with keyboard/mouse
input as the fallback. Synchronous; call from worker threads. CI-tested only.

UI Automation first: controls are found by type + name (what screen readers
use), pressed with their own Invoke/Toggle/Select actions when possible; only
if that fails do we click their on-screen centre.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from pathlib import Path
from typing import Any

import psutil

from shilex.platform.base import TargetApp, UiElement
from shilex.platform.windows import input as win_input
from shilex.platform.windows.com import ensure_com

log = logging.getLogger(__name__)

# UIA control type ids -> the role names the tools use (as on macOS, lower case).
ROLES = {
    50000: "button", 50002: "checkbox", 50003: "combobox", 50004: "textfield",
    50005: "link", 50007: "listitem", 50011: "menuitem", 50013: "radiobutton",
    50015: "slider", 50019: "tab", 50024: "treeitem", 50029: "cell", 50030: "document",
    50031: "splitbutton",
}  # fmt: skip
TEXT_INPUT = frozenset({"textfield", "combobox", "document"})  # document: Word, Notepad
MAX_ELEMENTS = 80
_TREE_DESCENDANTS = 4
_CONTROL_TYPE_PROPERTY = 30003
# Pattern ids, tried in this order to "press" a control without the mouse.
_INVOKE, _TOGGLE, _SELECTION_ITEM, _EXPAND_COLLAPSE = 10000, 10015, 10010, 10005

_local = threading.local()


def uia_for_thread() -> tuple[Any, Any]:
    """(generated UIA module, IUIAutomation) for this thread."""
    if getattr(_local, "uia", None) is None:
        ensure_com()
        import comtypes.client

        comtypes.client.GetModule("UIAutomationCore.dll")
        from comtypes.gen import UIAutomationClient as UIA

        _local.mod = UIA
        _local.uia = comtypes.client.CreateObject(UIA.CUIAutomation, interface=UIA.IUIAutomation)
    return _local.mod, _local.uia


def _actionable_condition(uia: Any) -> Any:
    condition = None
    for control_type in ROLES:
        one = uia.CreatePropertyCondition(_CONTROL_TYPE_PROPERTY, control_type)
        condition = one if condition is None else uia.CreateOrCondition(condition, one)
    return condition


def _center(element: Any) -> tuple[float, float] | None:
    rect = element.CurrentBoundingRectangle
    width, height = rect.right - rect.left, rect.bottom - rect.top
    if width <= 0 or height <= 0:
        return None
    return rect.left + width / 2, rect.top + height / 2


def _label(element: Any, role: str) -> str:
    name = str(element.CurrentName or "").strip()
    if name:
        return name[:120]
    if role in TEXT_INPUT:
        help_text = str(element.CurrentHelpText or "").strip()
        return help_text[:120]
    return ""


def _app_for(pid: int) -> TargetApp | None:
    try:
        exe = psutil.Process(pid).name()
    except psutil.Error:
        return None
    return TargetApp(pid=pid, name=Path(exe).stem, bundle_id=exe.lower())


class WindowsUiControl:
    def __init__(self) -> None:
        self._last_external: TargetApp | None = None
        self._own_pid = os.getpid()

    # -- which app are we acting on ------------------------------------------------

    def _frontmost(self) -> TargetApp | None:
        hwnd = win_input.foreground_window()
        return _app_for(win_input.window_pid(hwnd)) if hwnd else None

    def remember_frontmost(self) -> None:
        app = self._frontmost()
        if app is not None and app.pid != self._own_pid:
            self._last_external = app

    def target_app(self) -> TargetApp | None:
        app = self._frontmost()
        if app is not None and app.pid != self._own_pid:
            return app
        return self._last_external

    def activate(self, app: TargetApp) -> None:
        win_input.bring_to_front(win_input.main_window(app.pid))

    # -- reading the UI ----------------------------------------------------------

    def elements(self, app: TargetApp, query: str = "") -> list[UiElement]:
        """Controls in the app's main window, optionally only those whose name contains
        every query word."""
        words = [w for w in query.lower().split() if w]
        hwnd = win_input.main_window(app.pid)
        if not hwnd:
            return []
        _, uia = uia_for_thread()
        window = uia.ElementFromHandle(hwnd)
        matches = window.FindAll(_TREE_DESCENDANTS, _actionable_condition(uia))
        found: list[UiElement] = []
        for index in range(matches.Length):
            element = matches.GetElement(index)
            try:
                if element.CurrentIsOffscreen:
                    continue
                role = ROLES.get(int(element.CurrentControlType), "")
                label = _label(element, role)
                if not label and role not in TEXT_INPUT:
                    continue
                if words and not all(w in label.lower() for w in words):
                    continue
                found.append(
                    UiElement(
                        ref=f"e{len(found) + 1}",
                        role=role,
                        label=label or "(text field)",
                        enabled=bool(element.CurrentIsEnabled),
                        center=_center(element),
                        handle=element,
                    )
                )
            except Exception:  # COMError: the control went away while reading
                log.debug("control went away while reading", exc_info=True)
                continue
            if len(found) >= MAX_ELEMENTS:
                break
        return found

    # -- acting ------------------------------------------------------------------------

    def press(self, app: TargetApp, element: UiElement) -> str:
        mod, _ = uia_for_thread()
        attempts = (
            (_INVOKE, mod.IUIAutomationInvokePattern, "Invoke"),
            (_TOGGLE, mod.IUIAutomationTogglePattern, "Toggle"),
            (_SELECTION_ITEM, mod.IUIAutomationSelectionItemPattern, "Select"),
            (_EXPAND_COLLAPSE, mod.IUIAutomationExpandCollapsePattern, "Expand"),
        )
        for pattern_id, interface, method in attempts:
            try:
                pattern = element.handle.GetCurrentPattern(pattern_id)
                if pattern:
                    getattr(pattern.QueryInterface(interface), method)()
                    return "pressed"
            except Exception:
                log.debug("pattern %s failed", pattern_id, exc_info=True)
        if element.center is None:
            raise RuntimeError("element has no on-screen position")
        self.activate(app)
        win_input.click(*element.center)
        return "clicked"

    def click_at(self, x: float, y: float) -> None:
        """Bring the app under the point to the front, hover, then click."""
        pid = self._pid_at(x, y)
        if pid is not None and pid != self._own_pid:
            win_input.bring_to_front(win_input.main_window(pid))
        win_input.click(x, y)

    def _element_at(self, x: float, y: float) -> Any:
        mod, uia = uia_for_thread()
        return uia.ElementFromPoint(mod.tagPOINT(int(x), int(y)))

    def _pid_at(self, x: float, y: float) -> int | None:
        try:
            return int(self._element_at(x, y).CurrentProcessId)
        except Exception:
            return None

    def visible_text(self, app: TargetApp, limit: int = 6000) -> str:
        """Text controls, documents and links of the main window, in tree (reading) order."""
        hwnd = win_input.main_window(app.pid)
        if not hwnd:
            return ""
        mod, uia = uia_for_thread()
        condition = None
        for control_type in (50020, 50030, 50004, 50005):  # text, document, edit, hyperlink
            one = uia.CreatePropertyCondition(_CONTROL_TYPE_PROPERTY, control_type)
            condition = one if condition is None else uia.CreateOrCondition(condition, one)
        matches = uia.ElementFromHandle(hwnd).FindAll(_TREE_DESCENDANTS, condition)
        lines: list[str] = []
        for index in range(matches.Length):
            element = matches.GetElement(index)
            try:
                text = str(element.CurrentName or "").strip()
                if int(element.CurrentControlType) in (50030, 50004):
                    pattern = element.GetCurrentPattern(10002)  # Value pattern
                    if pattern:
                        value = pattern.QueryInterface(mod.IUIAutomationValuePattern)
                        text = str(value.CurrentValue or "").strip() or text
            except Exception:
                log.debug("text element went away while reading", exc_info=True)
                continue
            if text and (not lines or lines[-1] != text):
                lines.append(text)
        joined = "\n".join(lines)
        return joined[-limit:] if len(joined) > limit else joined

    def element_at(self, x: float, y: float) -> tuple[str, str] | None:
        try:
            element = self._element_at(x, y)
            role = ROLES.get(int(element.CurrentControlType), "element")
            return role, _label(element, role)
        except Exception:
            return None

    def focus(self, element: UiElement) -> None:
        element.handle.SetFocus()

    def type_text(self, app: TargetApp, text: str) -> None:
        self.activate(app)
        win_input.type_unicode(text)

    def key_combo(self, app: TargetApp, combo: str) -> None:
        win_input.parse_combo(combo)  # unknown keys fail before the app is touched
        self.activate(app)
        win_input.press_combo(combo)
        time.sleep(0.02)

    def scroll(self, app: TargetApp, lines: int) -> None:
        """Positive scrolls down. Uses Page keys, which every scrollable view honours."""
        key = "pagedown" if lines > 0 else "pageup"
        for _ in range(max(1, min(10, abs(lines)))):
            self.key_combo(app, key)
            time.sleep(0.05)
