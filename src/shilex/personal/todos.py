"""Local to-do list.

Stored statuses are only open / waiting / completed. The views the user
talks about are derived from the due date relative to today, so a task due
tomorrow moves from Upcoming to Today by itself:

    completed            -> Completed
    waiting              -> Waiting
    open, due <= today   -> Today (overdue included)
    open, due > today    -> Upcoming
    open, no due date    -> Inbox
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import date, datetime
from enum import StrEnum
from typing import Any, ClassVar

from rapidfuzz import fuzz

from shilex.core.clock import Clock
from shilex.core.events import EventBus, EventPayload
from shilex.core.ids import new_id
from shilex.storage.database import Database

FUZZY_MIN = 70.0


class Status(StrEnum):
    OPEN = "open"
    WAITING = "waiting"
    COMPLETED = "completed"


class View(StrEnum):
    INBOX = "inbox"
    TODAY = "today"
    UPCOMING = "upcoming"
    WAITING = "waiting"
    COMPLETED = "completed"
    OPEN = "all_open"


class TodosChanged(EventPayload):
    event_type: ClassVar[str] = "todos.changed"


@dataclass(frozen=True)
class Todo:
    id: str
    title: str
    status: Status
    due: date | None
    notes: str = ""
    waiting_on: str = ""

    def view(self, today: date) -> View:
        if self.status is Status.COMPLETED:
            return View.COMPLETED
        if self.status is Status.WAITING:
            return View.WAITING
        if self.due is None:
            return View.INBOX
        return View.TODAY if self.due <= today else View.UPCOMING

    def to_dict(self, today: date) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "status": self.status.value,
            "view": self.view(today).value,
            "due": self.due.isoformat() if self.due else None,
            "overdue": bool(self.due and self.due < today and self.status is Status.OPEN),
            "waiting_on": self.waiting_on,
            "notes": self.notes,
        }


_UNSET: Any = object()


class TodoList:
    def __init__(self, db: Database, owner_id: str, clock: Clock, bus: EventBus | None = None):
        self._db = db
        self._owner = owner_id
        self._clock = clock
        self._bus = bus

    def today(self) -> date:
        return self._clock.now().date()

    async def add(self, title: str, due: date | None = None, notes: str = "") -> Todo:
        now = self._clock.now().isoformat()
        todo_id = new_id("todo")
        await self._db.execute(
            "INSERT INTO todos(id, owner_id, title, notes, due_date, created_at, updated_at)"
            " VALUES (?,?,?,?,?,?,?)",
            (todo_id, self._owner, title, notes, due.isoformat() if due else None, now, now),
        )
        self._changed()
        todo = await self.get(todo_id)
        assert todo is not None
        return todo

    async def update(
        self,
        todo_id: str,
        *,
        title: str | None = None,
        due: date | None = _UNSET,
        status: Status | None = None,
        waiting_on: str | None = None,
        notes: str | None = None,
    ) -> Todo | None:
        sets: list[str] = []
        params: list[object] = []
        for column, value in (("title", title), ("waiting_on", waiting_on), ("notes", notes)):
            if value is not None:
                sets.append(f"{column}=?")
                params.append(value)
        if due is not _UNSET:
            sets.append("due_date=?")
            params.append(due.isoformat() if due else None)
        if status is not None:
            sets.append("status=?")
            params.append(status.value)
            sets.append("completed_at=?")
            params.append(self._clock.now().isoformat() if status is Status.COMPLETED else None)
        if sets:
            sets += ["updated_at=?", "rev=rev+1"]
            params += [self._clock.now().isoformat(), todo_id, self._owner]
            await self._db.execute(
                f"UPDATE todos SET {', '.join(sets)} WHERE id=? AND owner_id=?"  # noqa: S608
                " AND deleted_at IS NULL",
                params,
            )
            self._changed()
        return await self.get(todo_id)

    async def delete(self, todo_id: str) -> None:
        await self._db.execute(
            "UPDATE todos SET deleted_at=?, rev=rev+1 WHERE id=? AND owner_id=?",
            (self._clock.now().isoformat(), todo_id, self._owner),
        )
        self._changed()

    async def get(self, todo_id: str) -> Todo | None:
        rows = await self._query("id = ?", (todo_id,))
        return rows[0] if rows else None

    async def in_view(self, view: View, limit: int = 50) -> list[Todo]:
        today = self.today()
        if view is View.COMPLETED:
            rows = await self._query("status = 'completed'", (), order="completed_at DESC")
        else:
            rows = await self._query("status != 'completed'", ())
        if view not in (View.OPEN, View.COMPLETED):
            rows = [t for t in rows if t.view(today) is view]
        return rows[:limit]

    async def completed_since(self, since: datetime, limit: int = 50) -> list[Todo]:
        rows = await self._query(
            "status = 'completed' AND julianday(completed_at) >= julianday(?)",
            (since.isoformat(),),
            order="julianday(completed_at) DESC",
        )
        return rows[:limit]

    async def find(self, query: str) -> list[Todo]:
        """Open/waiting to-dos whose title matches ``query``, best first."""
        q = query.lower().strip()
        scored = []
        for todo in await self._query("status != 'completed'", ()):
            title = todo.title.lower()
            score = 100.0 if q in title else fuzz.token_set_ratio(q, title)
            if score >= FUZZY_MIN:
                scored.append((score, todo))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        if scored and scored[0][0] == 100.0:
            return [t for s, t in scored if s == 100.0]
        return [t for _, t in scored]

    async def _query(
        self,
        where: str,
        params: tuple[object, ...],
        order: str = "due_date IS NULL, due_date, created_at",
    ) -> list[Todo]:
        def read(conn: sqlite3.Connection) -> list[Todo]:
            rows = conn.execute(
                "SELECT id, title, status, due_date, notes, waiting_on FROM todos"  # noqa: S608
                f" WHERE {where} AND owner_id = ? AND deleted_at IS NULL ORDER BY {order}",
                (*params, self._owner),
            ).fetchall()
            return [
                Todo(
                    r[0], r[1], Status(r[2]), date.fromisoformat(r[3]) if r[3] else None, r[4], r[5]
                )
                for r in rows
            ]

        return await self._db.run(read)

    def _changed(self) -> None:
        if self._bus is not None:
            self._bus.publish(TodosChanged())
