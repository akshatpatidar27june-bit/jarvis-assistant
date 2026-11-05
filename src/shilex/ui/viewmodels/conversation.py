"""Transcript list model and transient notices (toasts)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from PySide6.QtCore import (
    QAbstractListModel,
    QByteArray,
    QModelIndex,
    QObject,
    QPersistentModelIndex,
    Qt,
    Signal,
)

from shilex.ui.viewmodels.base import EventHandler, prop

MAX_TURNS = 200
_ROLES = {
    Qt.ItemDataRole.UserRole + 1: b"role",
    Qt.ItemDataRole.UserRole + 2: b"text",
    Qt.ItemDataRole.UserRole + 3: b"final",
    Qt.ItemDataRole.UserRole + 4: b"time",
}
_KEYS = {role: name.decode() for role, name in _ROLES.items()}


def _when(iso: str) -> str:
    """'4:28 PM' today, '13 Oct, 4:28 PM' for older turns."""
    try:
        at = datetime.fromisoformat(iso)
    except ValueError:
        return ""
    clock = at.strftime("%I:%M %p").lstrip("0")
    return clock if at.date() == datetime.now(at.tzinfo).date() else f"{at.day} {at:%b}, {clock}"


class TranscriptModel(QAbstractListModel, EventHandler):
    countChanged = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._rows: list[dict[str, Any]] = []
        self._index_by_turn: dict[str, int] = {}

    def rowCount(self, parent: QModelIndex | QPersistentModelIndex = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(self._rows)

    def roleNames(self) -> dict[int, QByteArray]:
        return {role: QByteArray(name) for role, name in _ROLES.items()}

    def data(self, index: QModelIndex | QPersistentModelIndex, role: int = 0) -> Any:
        if not index.isValid() or role not in _KEYS:
            return None
        return self._rows[index.row()][_KEYS[role]]

    def handle(self, event_type: str, payload: dict[str, Any]) -> None:
        if event_type != "transcript.updated":
            return
        turn_id = payload["turn_id"]
        row = self._index_by_turn.get(turn_id)
        if row is not None:
            self._rows[row].update(text=payload["text"], final=payload["final"])
            idx = self.index(row)
            self.dataChanged.emit(idx, idx)
            return
        self._trim()
        position = len(self._rows)
        self.beginInsertRows(QModelIndex(), position, position)
        self._rows.append(
            {
                "role": payload["role"],
                "text": payload["text"],
                "final": payload["final"],
                "time": datetime.now().strftime("%I:%M %p").lstrip("0"),
            }
        )
        self._index_by_turn[turn_id] = position
        self.endInsertRows()
        self.countChanged.emit()

    def load_history(self, turns: list[dict[str, Any]]) -> None:
        """Saved turns from earlier sessions, shown once at start (before any new ones)."""
        if self._rows or not turns:
            return
        self.beginResetModel()
        self._rows = [
            {"role": t["role"], "text": t["text"], "final": True, "time": _when(t["at"])}
            for t in turns[-MAX_TURNS:]
        ]
        self.endResetModel()
        self.countChanged.emit()

    def clear(self) -> None:
        self.beginResetModel()
        self._rows, self._index_by_turn = [], {}
        self.endResetModel()
        self.countChanged.emit()

    def _trim(self) -> None:
        if len(self._rows) < MAX_TURNS:
            return
        drop = len(self._rows) - MAX_TURNS + 1
        self.beginRemoveRows(QModelIndex(), 0, drop - 1)
        del self._rows[:drop]
        self._index_by_turn = {tid: i - drop for tid, i in self._index_by_turn.items() if i >= drop}
        self.endRemoveRows()


class NoticeViewModel(QObject, EventHandler):
    """Latest user-facing notice. QML shows it as a toast and hides it."""

    changed = Signal()
    posted = Signal()

    message = prop("message", str, changed)
    level = prop("level", str, changed)
    serial = prop("serial", int, changed)

    def __init__(self) -> None:
        super().__init__()
        self._message = ""
        self._level = "info"
        self._serial = 0

    def handle(self, event_type: str, payload: dict[str, Any]) -> None:
        if event_type == "notice":
            self.post(payload["level"], payload["message"])

    def post(self, level: str, message: str) -> None:
        self._level, self._message = level, message
        self._serial += 1
        self.changed.emit()
        self.posted.emit()
