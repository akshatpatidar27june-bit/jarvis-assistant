"""Current task timeline, recent tasks, and pending confirmations."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QObject, Signal

from shilex.ui.viewmodels.base import EventHandler, prop

RECENT_LIMIT = 8


class TasksViewModel(QObject, EventHandler):
    changed = Signal()

    current = prop("current", "QVariantMap", changed)
    hasCurrent = prop("hasCurrent", bool, changed)
    recent = prop("recent", "QVariantList", changed)
    activeCount = prop("activeCount", int, changed)

    def __init__(self) -> None:
        super().__init__()
        self._current: dict[str, Any] = {}
        self._hasCurrent = False
        self._recent: list[dict[str, Any]] = []
        self._activeCount = 0
        self._active: dict[str, dict[str, Any]] = {}

    def apply_snapshot(self, snapshot: dict[str, Any]) -> None:
        self._active = {t["id"]: t for t in snapshot["active_tasks"]}
        self._recent = snapshot["recent_tasks"][:RECENT_LIMIT]
        self._refresh(next(iter(self._active.values()), None))

    def handle(self, event_type: str, payload: dict[str, Any]) -> None:
        if event_type != "task.updated":
            return
        task = payload["task"]
        if task["state"] in ("completed", "failed", "cancelled"):
            self._active.pop(task["id"], None)
            self._recent = [task, *[t for t in self._recent if t["id"] != task["id"]]][
                :RECENT_LIMIT
            ]
        else:
            self._active[task["id"]] = task
        self._refresh(task)

    def _refresh(self, focus: dict[str, Any] | None) -> None:
        # Show the task that just changed; it stays visible after finishing
        # until another task takes over (QML fades finished tasks).
        if focus is not None:
            self._current = focus
            self._hasCurrent = True
        self._activeCount = len(self._active)
        self.changed.emit()


class ConfirmationsViewModel(QObject, EventHandler):
    changed = Signal()

    pending = prop("pending", "QVariantList", changed)
    first = prop("first", "QVariantMap", changed)
    count = prop("count", int, changed)

    def __init__(self) -> None:
        super().__init__()
        self._items: dict[str, dict[str, Any]] = {}
        self._pending: list[dict[str, Any]] = []
        self._first: dict[str, Any] = {}
        self._count = 0

    def apply_snapshot(self, snapshot: dict[str, Any]) -> None:
        self._items = {c["id"]: c for c in snapshot["pending_confirmations"]}
        self._refresh()

    def handle(self, event_type: str, payload: dict[str, Any]) -> None:
        if event_type == "confirmation.requested":
            request = payload["request"]
            self._items[request["id"]] = request
        elif event_type == "confirmation.resolved":
            self._items.pop(payload["request"]["id"], None)
        else:
            return
        self._refresh()

    def _refresh(self) -> None:
        self._pending = list(self._items.values())
        self._first = self._pending[0] if self._pending else {}
        self._count = len(self._pending)
        self.changed.emit()
