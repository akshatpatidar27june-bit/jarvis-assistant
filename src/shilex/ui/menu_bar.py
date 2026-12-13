"""Menu-bar icon: JARVIS keeps running here when its window is closed.

Shows the connection and mic state, waiting approvals, and quick controls.
The icon is drawn in code as a template image so macOS tints it for light
and dark menu bars.
"""

from __future__ import annotations

import logging
import sys
from collections.abc import Callable

from PySide6.QtCore import QObject, QPointF, Qt, Slot
from PySide6.QtGui import QAction, QColor, QCursor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from shilex.branding import APP_DISPLAY_NAME, ASSISTANT_NAME
from shilex.ui.bridge.core_bridge import CoreBridge

log = logging.getLogger(__name__)

_CONNECTION = {
    "connected": "Connected",
    "connecting": "Connecting…",
    "reconnecting": "Reconnecting…",
    "degraded": "Waiting for the AI…",
    "offline": "Offline",
    "standby": "Standby",
}


def _icon(listening: bool) -> QIcon:
    """A ring (the assistant's orb); filled centre while the mic is on."""
    size = 36  # 18 pt @2x
    pixmap = QPixmap(size, size)
    pixmap.setDevicePixelRatio(2.0)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    # macOS tints a black template image; Windows shows colours as they are, on a
    # light or dark taskbar, so use the app's accent colour there.
    colour = QColor("black") if sys.platform == "darwin" else QColor("#5EEAD4")
    painter.setPen(QPen(colour, 1.6))
    centre = QPointF(9, 9)
    painter.drawEllipse(centre, 7, 7)
    painter.setBrush(colour)
    painter.drawEllipse(centre, 3.6 if listening else 1.6, 3.6 if listening else 1.6)
    painter.end()
    icon = QIcon(pixmap)
    icon.setIsMask(sys.platform == "darwin")  # template image: tinted by macOS
    return icon


class MenuBar(QObject):
    def __init__(self, app: QApplication, bridge: CoreBridge, show_window: Callable[[], None]):
        super().__init__(app)
        self._bridge = bridge
        self._listening: bool | None = None
        self._told_hidden = False
        self._tray = QSystemTrayIcon(app)
        menu = QMenu()
        self._status = menu.addAction("")
        self._status.setEnabled(False)
        self._approvals = menu.addAction("", show_window)
        menu.addSeparator()
        menu.addAction(f"Open {ASSISTANT_NAME}", show_window)
        self._mic = menu.addAction("", bridge.toggleListening)
        self._screen = menu.addAction("Stop Live Screen", bridge.toggleLiveScreen)
        menu.addSeparator()
        quit_action = QAction(f"Quit {APP_DISPLAY_NAME}", menu)
        quit_action.triggered.connect(app.quit)
        menu.addAction(quit_action)
        self._menu = menu
        if sys.platform == "darwin":
            # Not setContextMenu: on macOS 27, Qt 6.11's status-menu observer reads
            # clickCount from the system-defined event that opens it and AppKit aborts
            # the app. Popping the menu from our own click handler keeps a mouse event
            # current, which is safe.
            self._tray.activated.connect(lambda _reason: self._popup_menu())
        else:
            self._tray.setContextMenu(menu)
            self._tray.activated.connect(lambda _reason: show_window())
        bridge.status.changed.connect(self._refresh)
        bridge.confirmations.changed.connect(self._refresh)
        self._refresh()
        self._tray.show()

    def _popup_menu(self) -> None:
        area = self._tray.geometry()
        self._menu.popup(area.bottomLeft() if area.isValid() else QCursor.pos())

    @Slot()
    def windowHidden(self) -> None:
        if not self._told_hidden:
            self._told_hidden = True
            where = (
                "in the menu bar. Quit from there or with ⌘Q."
                if sys.platform == "darwin"
                else "near the clock (click ^ if it's hidden). Right-click it to quit."
            )
            self._tray.showMessage(f"{ASSISTANT_NAME} is still running", f"Find it {where}")

    @Slot(str)
    def remind(self, label: str) -> None:
        self._tray.showMessage(f"{ASSISTANT_NAME} reminder", label)

    def _refresh(self) -> None:
        status = self._bridge.status
        listening = bool(status.property("listening"))
        connection = _CONNECTION.get(str(status.property("connectionState")), "")
        waiting = int(self._bridge.confirmations.property("count") or 0)
        screen = bool(status.property("screenActive"))

        if listening != self._listening:
            self._listening = listening
            self._tray.setIcon(_icon(listening))
        mic = "Mic on" if listening else "Mic off"
        self._status.setText(f"{ASSISTANT_NAME} · {connection} · {mic}")
        self._tray.setToolTip(f"{ASSISTANT_NAME}: {connection}, {mic.lower()}")
        self._mic.setText("Turn Mic Off" if listening else "Turn Mic On")
        self._approvals.setVisible(waiting > 0)
        self._approvals.setText(
            f"⚠ {waiting} approval{'s' if waiting != 1 else ''} waiting — open {ASSISTANT_NAME}"
        )
        self._screen.setVisible(screen)


def available() -> bool:
    return QSystemTrayIcon.isSystemTrayAvailable()
