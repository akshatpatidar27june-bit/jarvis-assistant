"""Computer control on macOS through the Accessibility API (AX), with keyboard/mouse
events as the fallback. Synchronous; call from worker threads.

Accessibility first: elements are found by role + label (exact, reliable),
pressed with AXPress when possible; only if that fails do we click their
on-screen centre. Keyboard events are posted to the target process only.
"""

from __future__ import annotations

import logging
import os
import subprocess
import time
from collections import Counter
from typing import Any

from shilex.platform.base import TargetApp, UiElement
from shilex.platform.macos import ax

log = logging.getLogger(__name__)

ACTIONABLE = frozenset({
    "AXButton", "AXCheckBox", "AXRadioButton", "AXPopUpButton", "AXMenuButton", "AXLink",
    "AXTextField", "AXTextArea", "AXComboBox", "AXSearchField", "AXMenuItem", "AXTab",
    "AXDisclosureTriangle", "AXSlider", "AXIncrementor", "AXCell",
})  # fmt: skip
TEXT_INPUT = frozenset({"AXTextField", "AXTextArea", "AXComboBox", "AXSearchField"})
TEXT_ROLES = frozenset({"AXStaticText", "AXText"})
MAX_ELEMENTS = 80
MAX_WALK = 12000
TREE_SETTLE_S = 0.8  # Electron apps need a moment to build their accessibility tree
SPARSE = 3

# Virtual key codes (US layout positions) for shortcuts.
KEYCODES: dict[str, int] = {
    **{c: k for c, k in zip("asdfhgzxcv", (0, 1, 2, 3, 4, 5, 6, 7, 8, 9), strict=True)},
    "b": 11, "q": 12, "w": 13, "e": 14, "r": 15, "y": 16, "t": 17, "1": 18, "2": 19, "3": 20,
    "4": 21, "6": 22, "5": 23, "=": 24, "9": 25, "7": 26, "-": 27, "8": 28, "0": 29, "]": 30,
    "o": 31, "u": 32, "[": 33, "i": 34, "p": 35, "l": 37, "j": 38, "'": 39, "k": 40, ";": 41,
    "\\": 42, ",": 43, "/": 44, "n": 45, "m": 46, ".": 47, "`": 50,
    "return": 36, "enter": 36, "tab": 48, "space": 49, "delete": 51, "backspace": 51,
    "escape": 53, "esc": 53, "forwarddelete": 117, "home": 115, "end": 119, "pageup": 116,
    "pagedown": 121, "left": 123, "right": 124, "down": 125, "up": 126,
    "f1": 122, "f2": 120, "f3": 99, "f4": 118, "f5": 96, "f6": 97,
}  # fmt: skip


def _flags() -> dict[str, int]:
    import Quartz

    return {
        "cmd": Quartz.kCGEventFlagMaskCommand,
        "command": Quartz.kCGEventFlagMaskCommand,
        "shift": Quartz.kCGEventFlagMaskShift,
        "alt": Quartz.kCGEventFlagMaskAlternate,
        "option": Quartz.kCGEventFlagMaskAlternate,
        "ctrl": Quartz.kCGEventFlagMaskControl,
        "control": Quartz.kCGEventFlagMaskControl,
    }


def _label(n: ax.Node, element: Any) -> str:
    for name in ("AXTitle", "AXDescription"):
        value = ax.attr(element, name)
        if isinstance(value, str) and value.strip():
            return value.strip()
    if n.role in TEXT_INPUT:
        placeholder = ax.attr(element, "AXPlaceholderValue")
        if isinstance(placeholder, str) and placeholder.strip():
            return placeholder.strip()
    if n.value.strip() and n.role not in TEXT_INPUT:
        return n.value.strip()[:80]
    help_text = ax.attr(element, "AXHelp")
    return help_text.strip() if isinstance(help_text, str) else ""


def _center(element: Any) -> tuple[float, float] | None:
    import ApplicationServices as AS

    pos, size = ax.attr(element, "AXPosition"), ax.attr(element, "AXSize")
    if pos is None or size is None:
        return None
    ok_p, point = AS.AXValueGetValue(pos, AS.kAXValueCGPointType, None)
    ok_s, dims = AS.AXValueGetValue(size, AS.kAXValueCGSizeType, None)
    if not (ok_p and ok_s) or dims.width <= 0 or dims.height <= 0:
        return None
    return point.x + dims.width / 2, point.y + dims.height / 2


class MacUiControl:
    def __init__(self) -> None:
        self._last_external: TargetApp | None = None
        self._own_pid = os.getpid()
        self._asked_tree: set[int] = set()  # apps asked to build their web tree
        self._enhanced: set[int] = set()

    # -- which app are we acting on ------------------------------------------------

    def remember_frontmost(self) -> None:
        """Called periodically: remember the last app in front that isn't JARVIS."""
        app = self._frontmost()
        if app is not None and app.pid != self._own_pid:
            self._last_external = app

    def target_app(self) -> TargetApp | None:
        app = self._frontmost()
        if app is not None and app.pid != self._own_pid:
            return app
        return self._last_external

    def _frontmost(self) -> TargetApp | None:
        from AppKit import NSWorkspace

        app = NSWorkspace.sharedWorkspace().frontmostApplication()
        if app is None:
            return None
        return TargetApp(
            pid=int(app.processIdentifier()),
            name=str(app.localizedName() or ""),
            bundle_id=str(app.bundleIdentifier() or ""),
        )

    def activate(self, app: TargetApp) -> None:
        from AppKit import NSApplicationActivateIgnoringOtherApps, NSRunningApplication

        running = NSRunningApplication.runningApplicationWithProcessIdentifier_(app.pid)
        if running is not None:
            running.activateWithOptions_(NSApplicationActivateIgnoringOtherApps)
            time.sleep(0.25)

    # -- reading the UI ----------------------------------------------------------

    def elements(self, app: TargetApp, query: str = "") -> list[UiElement]:
        """Controls in the focused window. With ``query``, the whole window is searched
        and only controls whose label contains every query word are returned.

        Chromium/Electron apps (Chrome, ChatGPT, Slack, VS Code…) build their web
        accessibility tree only when asked, and it takes a moment: the first read of
        such an app waits for it, and an almost empty window gets one more try with the
        setting screen readers use.
        """
        words = [w for w in query.lower().split() if w]
        root = ax.app_element(app.pid)
        if app.pid not in self._asked_tree:
            self._asked_tree.add(app.pid)
            if ax.set_attr(root, "AXManualAccessibility", True):
                time.sleep(TREE_SETTLE_S)  # an Electron app: let it build the tree
        found, roles = self._collect(root, words)
        if len(found) < SPARSE and app.pid not in self._enhanced:
            self._enhanced.add(app.pid)
            if ax.set_attr(root, "AXEnhancedUserInterface", True):
                time.sleep(TREE_SETTLE_S)
                found, roles = self._collect(root, words)
        if len(found) < SPARSE:  # what kinds of things are there (never their text)
            log.info("%s shows few controls: %s", app.name, dict(roles.most_common(8)))
        return found

    def _collect(self, root: Any, words: list[str]) -> tuple[list[UiElement], Counter[str]]:
        window = ax.attr(root, "AXFocusedWindow") or ax.attr(root, "AXMainWindow") or root
        found: list[UiElement] = []
        roles: Counter[str] = Counter()
        for n in ax.walk(window, MAX_WALK):
            roles[n.role] += 1
            if n.role not in ACTIONABLE:
                continue
            label = _label(n, n.element)
            if not label and n.role not in TEXT_INPUT:
                continue
            if words and not all(w in label.lower() for w in words):
                continue
            enabled = ax.attr(n.element, "AXEnabled")
            found.append(
                UiElement(
                    ref=f"e{len(found) + 1}",
                    role=n.role.removeprefix("AX").lower(),
                    label=label or "(text field)",
                    enabled=enabled is not False,
                    center=_center(n.element),
                    handle=n.element,
                )
            )
            if len(found) >= MAX_ELEMENTS:
                break
        return found, roles

    def visible_text(self, app: TargetApp, limit: int = 6000) -> str:
        root = ax.app_element(app.pid)
        if app.pid not in self._asked_tree:
            self.elements(app)  # makes Electron apps build their tree first
        window = ax.attr(root, "AXFocusedWindow") or ax.attr(root, "AXMainWindow") or root
        lines: list[str] = []
        for n in ax.walk_in_order(window, MAX_WALK):
            if n.role in TEXT_ROLES or n.role in TEXT_INPUT:
                text = n.value.strip()
            elif n.role in ("AXHeading", "AXLink"):
                text = _label(n, n.element)
            else:
                continue
            if text and (not lines or lines[-1] != text):
                lines.append(text)
        joined = "\n".join(lines)
        return joined[-limit:] if len(joined) > limit else joined

    # -- acting ------------------------------------------------------------------------

    def press(self, app: TargetApp, element: UiElement) -> str:
        import ApplicationServices as AS

        if AS.AXUIElementPerformAction(element.handle, "AXPress") == 0:
            return "pressed"
        if element.center is None:
            raise RuntimeError("element has no on-screen position")
        self.activate(app)
        self.click_at(*element.center)
        return "clicked"

    def click_at(self, x: float, y: float) -> None:
        """Bring the app under the point to the front, hover, then click.

        On macOS the first click into an inactive window often only activates it,
        so we activate first; web players also need a hover before a click lands.
        """
        import Quartz

        pid = self._pid_at(x, y)
        if pid is not None and pid != self._own_pid:
            self.activate(TargetApp(pid=pid, name="", bundle_id=""))
        point = Quartz.CGPointMake(x, y)
        move = Quartz.CGEventCreateMouseEvent(
            None, Quartz.kCGEventMouseMoved, point, Quartz.kCGMouseButtonLeft
        )
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, move)
        time.sleep(0.15)
        for kind in (Quartz.kCGEventLeftMouseDown, Quartz.kCGEventLeftMouseUp):
            event = Quartz.CGEventCreateMouseEvent(None, kind, point, Quartz.kCGMouseButtonLeft)
            Quartz.CGEventPost(Quartz.kCGHIDEventTap, event)
            time.sleep(0.06)

    @staticmethod
    def _pid_at(x: float, y: float) -> int | None:
        import ApplicationServices as AS

        system = AS.AXUIElementCreateSystemWide()
        err, element = AS.AXUIElementCopyElementAtPosition(system, x, y, None)
        if err != 0 or element is None:
            return None
        err, pid = AS.AXUIElementGetPid(element, None)
        return int(pid) if err == 0 else None

    def element_at(self, x: float, y: float) -> tuple[str, str] | None:
        import ApplicationServices as AS

        system = AS.AXUIElementCreateSystemWide()
        err, element = AS.AXUIElementCopyElementAtPosition(system, x, y, None)
        if err != 0 or element is None:
            return None
        n = ax.node(element)
        return n.role.removeprefix("AX").lower(), _label(n, element)

    def focus(self, element: UiElement) -> None:
        ax.set_attr(element.handle, "AXFocused", True)

    def type_text(self, app: TargetApp, text: str) -> None:
        import Quartz

        self.activate(app)
        for start in range(0, len(text), 16):
            chunk = text[start : start + 16]
            for down in (True, False):
                event = Quartz.CGEventCreateKeyboardEvent(None, 0, down)
                Quartz.CGEventKeyboardSetUnicodeString(event, len(chunk), chunk)
                Quartz.CGEventPostToPid(app.pid, event)
            time.sleep(0.02)

    def key_combo(self, app: TargetApp, combo: str) -> None:
        import Quartz

        parts = [p.strip().lower() for p in combo.replace(" ", "").split("+") if p.strip()]
        key = parts[-1] if parts else ""
        if key not in KEYCODES:
            raise ValueError(f"unknown key {key!r}")
        flags = 0
        for mod in parts[:-1]:
            if mod not in _flags():
                raise ValueError(f"unknown modifier {mod!r}")
            flags |= _flags()[mod]
        self.activate(app)
        for down in (True, False):
            event = Quartz.CGEventCreateKeyboardEvent(None, KEYCODES[key], down)
            Quartz.CGEventSetFlags(event, flags)
            Quartz.CGEventPostToPid(app.pid, event)
            time.sleep(0.02)

    def scroll(self, app: TargetApp, lines: int) -> None:
        """Positive scrolls down. Uses Page keys, which every scrollable view honours."""
        key = "pagedown" if lines > 0 else "pageup"
        for _ in range(max(1, min(10, abs(lines)))):
            self.key_combo(app, key)
            time.sleep(0.05)


def accessibility_settings() -> None:
    subprocess.run(
        ["open", "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility"],
        check=False,
    )
