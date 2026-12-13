"""Qt clipboard observation and desktop utility UI commands."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from PySide6.QtCore import QMimeData, QObject, Signal, Slot
from PySide6.QtGui import QGuiApplication

from shilex.ui.viewmodels.base import prop

if TYPE_CHECKING:
    from shilex.ui.bridge.core_bridge import CoreBridge


def clipboard_text(mime: QMimeData | None) -> str:
    if mime is None or not mime.hasText() or mime.hasFormat("x-kde-passwordManagerHint"):
        return ""
    for format_name in mime.formats():
        marker = format_name.casefold()
        if "excludeclipboardcontentfrommonitorprocessing" in marker:
            return ""
        if "canincludeinclipboardhistory" in marker:
            value = mime.data(format_name).data()
            if not value or int.from_bytes(value, "little") == 0:
                return ""
    return mime.text()


class DesktopUtilitiesBridge(QObject):
    changed = Signal()
    openHighlight = Signal()
    highlightSent = Signal()
    reminderDue = Signal(str)
    timerCreated = Signal()
    clipboardItems = prop("clipboardItems", "QVariantList", changed)
    reminders = prop("reminders", "QVariantList", changed)
    lastDue = prop("lastDue", str, changed)
    selection = prop("selection", str, changed)
    highlightMessage = prop("highlightMessage", str, changed)
    highlightBusy = prop("highlightBusy", bool, changed)
    timerError = prop("timerError", str, changed)

    def __init__(self, bridge: CoreBridge) -> None:
        super().__init__(bridge)
        self._bridge = bridge
        self._clipboard = QGuiApplication.clipboard()
        self._clipboard.dataChanged.connect(self._clipboard_changed)
        self._show_history = False
        self._restoring = False
        self._clipboardItems: list[dict[str, str]] = []
        self._reminders: list[dict[str, str]] = []
        self._lastDue = ""
        self._selection = ""
        self._highlightMessage = ""
        self._highlightBusy = False
        self._timerError = ""
        self.refresh()

    def _clipboard_changed(self) -> None:
        privacy = self._bridge.settings.property("values").get("privacy", {})
        if self._restoring or not privacy.get("clipboard_history"):
            return
        text = clipboard_text(self._clipboard.mimeData())
        if text:
            self._bridge._call(lambda g: g.record_clip(text))

    def handle(self, event_type: str, payload: dict[str, Any]) -> None:
        if event_type == "desktop_utilities.changed":
            self.refresh()
        elif event_type == "desktop_utilities.reminder_due":
            self._lastDue = str(payload["label"])
            self.changed.emit()
            self._bridge.notices.post("info", f"Reminder: {self._lastDue}")
            self.reminderDue.emit(self._lastDue)

    def refresh(self) -> None:
        include_history = self._show_history

        def apply(snapshot: dict[str, Any]) -> None:
            self._clipboardItems = snapshot["clipboard"] if self._show_history else []
            self._reminders = snapshot["reminders"]
            self._lastDue = snapshot["last_due"]
            self.changed.emit()

        self._bridge._call(lambda g: g.utilities_snapshot(include_history), apply)

    @Slot(bool)
    def showHistory(self, visible: bool) -> None:
        self._show_history = visible
        if visible:
            self.refresh()
        else:
            self._clipboardItems = []
            self.changed.emit()

    @Slot()
    def clearHistory(self) -> None:
        self._bridge._call(lambda g: g.clear_clip_history())

    @Slot(str)
    def copyItem(self, text: str) -> None:
        self._restoring = True
        try:
            self._clipboard.setText(text)
        finally:
            self._restoring = False
        self._bridge.notices.post("info", "Copied to the clipboard.")

    @Slot()
    def captureHighlight(self) -> None:
        if self._highlightBusy:
            return
        self._highlightBusy = True
        self.changed.emit()

        def show(text: str, message: str = "") -> None:
            self._highlightBusy = False
            self._selection = text
            self._highlightMessage = message or (
                "" if text else "Select text in a supported Windows app and try again."
            )
            self.changed.emit()
            self.openHighlight.emit()

        self._bridge._call(
            lambda g: g.capture_highlight(), show, on_error=lambda error: show("", error)
        )

    @Slot(str)
    def askHighlight(self, operation: str) -> None:
        if self._highlightBusy or not self._selection:
            return
        self._highlightBusy = True
        self._highlightMessage = ""
        self.changed.emit()
        text = self._selection

        def done(error: str) -> None:
            self._highlightBusy = False
            self._highlightMessage = error
            if not error:
                self._selection = ""
            self.changed.emit()
            if not error:
                self.highlightSent.emit()

        self._bridge._call(lambda g: g.ask_highlight(text, operation), done, on_error=done)

    @Slot()
    def clearHighlight(self) -> None:
        self._selection = ""
        self._highlightMessage = ""
        self.changed.emit()

    @Slot(int, str)
    def addReminder(self, minutes: int, label: str) -> None:
        def result(error: str) -> None:
            self._timerError = error
            self.changed.emit()
            if not error:
                self.timerCreated.emit()

        self._bridge._call(lambda g: g.set_reminder(minutes * 60, label), result, on_error=result)

    @Slot(str)
    def cancelReminder(self, reminder_id: str) -> None:
        self._bridge._call(lambda g: g.cancel_reminder(reminder_id))
