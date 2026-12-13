"""Gmail inbox and open-message state for the desktop."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QObject, Signal

from shilex.ui.viewmodels.base import EventHandler, prop


class OpenMailViewModel(QObject, EventHandler):
    """The email opened from the dashboard."""

    changed = Signal()

    mail = prop("mail", "QVariantMap", changed)
    loading = prop("loading", bool, changed)
    inbox = prop("inbox", "QVariantMap", changed)
    inboxLoading = prop("inboxLoading", bool, changed)
    draftBusy = prop("draftBusy", bool, changed)
    draftSaved = prop("draftSaved", bool, changed)
    draftError = prop("draftError", str, changed)

    def __init__(self) -> None:
        super().__init__()
        self._mail: dict[str, Any] = {}
        self._loading = False
        self._inbox: dict[str, Any] = {}
        self._inboxLoading = False
        self._draftBusy = self._draftSaved = False
        self._draftError = ""

    def start_inbox(self) -> None:
        self._inbox, self._inboxLoading = {}, True
        self.changed.emit()

    def set_inbox(self, inbox: dict[str, Any]) -> None:
        self._inbox, self._inboxLoading = inbox, False
        self.changed.emit()

    def start_draft(self) -> bool:
        if self._draftBusy or self._draftSaved:
            return False
        self._draftBusy, self._draftError = True, ""
        self.changed.emit()
        return True

    def finish_draft(self, error: str) -> None:
        self._draftBusy, self._draftSaved, self._draftError = False, not error, error
        self.changed.emit()

    def start(self) -> None:
        self._mail, self._loading = {}, True
        self._draftBusy = self._draftSaved = False
        self._draftError = ""
        self.changed.emit()

    def set_mail(self, mail: dict[str, Any]) -> None:
        self._mail, self._loading = mail, False
        self.changed.emit()

    def clear(self) -> None:
        self._mail, self._loading = {}, False
        self._draftBusy = self._draftSaved = False
        self._draftError = ""
        self.changed.emit()

    def handle(self, event_type: str, payload: dict[str, Any]) -> None:
        return
