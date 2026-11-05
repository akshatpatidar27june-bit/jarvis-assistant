"""Make Qt overlay windows behave like macOS HUD panels.

Qt creates ``Qt.Tool`` windows as NSPanel but *activating* and hidden whenever
the app is inactive. For the approval popup and the screen indicator we need
the opposite: clickable without activating JARVIS (so the click lands and the
user stays in their app), visible over every app, Space and full-screen app.
"""

from __future__ import annotations

import logging
import sys

from PySide6.QtCore import QTimer
from PySide6.QtGui import QWindow

log = logging.getLogger(__name__)

_NONACTIVATING_PANEL = 1 << 7
_CAN_JOIN_ALL_SPACES = 1 << 0
_STATIONARY = 1 << 4
_FULLSCREEN_AUXILIARY = 1 << 8
_STATUS_LEVEL = 25  # NSStatusWindowLevel: above normal and floating windows


def _apply(window: QWindow) -> None:
    if sys.platform != "darwin":
        return
    try:
        import objc

        view = objc.objc_object(c_void_p=int(window.winId()))
        panel = view.window()
        if panel is None:
            return
        panel.setStyleMask_(panel.styleMask() | _NONACTIVATING_PANEL)
        # AppKit only honours the non-activating style when it's set at creation;
        # Qt creates the panel first, so tell the window server directly. Without
        # this a click activates JARVIS, the main window jumps forward and the
        # click is lost (verified on macOS 27). Private API, guarded.
        if panel.respondsToSelector_("_setPreventsActivation:"):
            panel._setPreventsActivation_(True)
        panel.setHidesOnDeactivate_(False)
        if hasattr(panel, "setFloatingPanel_"):
            panel.setFloatingPanel_(True)
        if hasattr(panel, "setBecomesKeyOnlyIfNeeded_"):
            panel.setBecomesKeyOnlyIfNeeded_(True)
        panel.setLevel_(_STATUS_LEVEL)
        panel.setCollectionBehavior_(_CAN_JOIN_ALL_SPACES | _STATIONARY | _FULLSCREEN_AUXILIARY)
    except Exception:
        log.exception("could not configure overlay window")


def make_overlay(window: QWindow) -> None:
    """Configure now and again every time it is shown (Qt may rebuild the panel)."""
    _apply(window)
    window.visibleChanged.connect(
        lambda visible: QTimer.singleShot(0, lambda: _apply(window)) if visible else None
    )
