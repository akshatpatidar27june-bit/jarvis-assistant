"""Routines: one phrase runs several steps ("Good morning Jarvis").

Steps are plain language ("Tell me today's calendar", "Set volume to 30%").
Running a routine hands them to the assistant, which does them in order with
its normal tools, so every approval rule still applies. A few examples are
created once; the user can change or delete them.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import ClassVar

from rapidfuzz import fuzz

from shilex.core.clock import Clock
from shilex.core.events import EventBus, EventPayload
from shilex.core.ids import new_id
from shilex.personal.contacts import normalise_name
from shilex.storage.database import Database
from shilex.storage.repositories import MetaStore

MAX_STEPS = 15
FUZZY_MIN = 80.0
SEEDED_KEY = "routines.seeded"

# General-purpose examples for every kind of user (not just creators).
DEFAULTS = (
    (
        "Good morning",
        ("good morning", "subah ki briefing", "morning briefing"),
        (
            "Give my daily briefing (one daily_briefing call)",
            "Ask if I want some music",
        ),
    ),
    (
        "Focus mode",
        ("focus mode", "kaam ka time", "start focus mode"),
        (
            "Pause any music that is playing",
            "Set the volume to 30%",
            "Quit WhatsApp",
            "Tell me to turn on Do Not Disturb (you can't change it yourself)",
            "Say 'Focus mode is on'",
        ),
    ),
    (
        "End of day",
        ("end of day", "din khatam", "wrap up my day"),
        (
            "My unfinished tasks for today",
            "Important unread emails I haven't answered (top 3)",
            "Tomorrow's first calendar event",
            "Ask if I want to move any unfinished task to tomorrow",
        ),
    ),
)


class RoutinesChanged(EventPayload):
    event_type: ClassVar[str] = "routines.changed"


@dataclass(frozen=True)
class Routine:
    id: str
    name: str
    phrases: tuple[str, ...]
    steps: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        return {"id": self.id, "name": self.name, "phrases": list(self.phrases),
                "steps": list(self.steps)}  # fmt: skip


class RoutineStore:
    def __init__(self, db: Database, owner_id: str, clock: Clock, bus: EventBus) -> None:
        self._db = db
        self._owner = owner_id
        self._clock = clock
        self._bus = bus

    async def seed_defaults(self, meta: MetaStore) -> None:
        """Create the example routines once (never again after the user deletes them)."""
        if meta.get_sync(SEEDED_KEY) == "1":
            return
        if not await self.all():
            for name, phrases, steps in DEFAULTS:
                await self.save(name, list(steps), list(phrases), notify=False)
        meta.set_sync(SEEDED_KEY, "1")

    async def all(self) -> list[Routine]:
        rows = await self._db.fetch_all(
            "SELECT id, name, phrases, steps FROM routines WHERE owner_id=? AND deleted_at IS NULL"
            " ORDER BY name",
            (self._owner,),
        )
        return [Routine(r[0], r[1], tuple(json.loads(r[2])), tuple(json.loads(r[3]))) for r in rows]

    async def find(self, name: str) -> Routine | None:
        wanted = normalise_name(name)
        best, score = None, 0.0
        for routine in await self.all():
            for label in (routine.name, *routine.phrases):
                s = fuzz.ratio(wanted, normalise_name(label))
                if s > score:
                    best, score = routine, s
        return best if score >= FUZZY_MIN else None

    async def save(
        self,
        name: str,
        steps: list[str],
        phrases: list[str] | None = None,
        routine_id: str | None = None,
        notify: bool = True,
    ) -> Routine:
        name = name.strip()
        steps = [s.strip() for s in steps if s.strip()][:MAX_STEPS]
        if not name or not steps:
            raise ValueError("a routine needs a name and at least one step")
        phrases = [p.strip() for p in (phrases or []) if p.strip()] or [name]
        now = self._clock.now().isoformat()
        existing = None if routine_id else await self.find(name)
        rid = routine_id or (existing.id if existing and existing.name.lower() == name.lower()
                             else None)  # fmt: skip
        if rid:
            await self._db.execute(
                "UPDATE routines SET name=?, phrases=?, steps=?, updated_at=?, rev=rev+1"
                " WHERE id=? AND owner_id=?",
                (name, json.dumps(phrases, ensure_ascii=False),
                 json.dumps(steps, ensure_ascii=False), now, rid, self._owner),
            )  # fmt: skip
        else:
            rid = new_id("rt")
            await self._db.execute(
                "INSERT INTO routines(id, owner_id, name, phrases, steps, created_at, updated_at)"
                " VALUES (?,?,?,?,?,?,?)",
                (rid, self._owner, name, json.dumps(phrases, ensure_ascii=False),
                 json.dumps(steps, ensure_ascii=False), now, now),
            )  # fmt: skip
        if notify:
            self._bus.publish(RoutinesChanged())
        return Routine(rid, name, tuple(phrases), tuple(steps))

    async def delete(self, routine_id: str) -> None:
        await self._db.execute(
            "UPDATE routines SET deleted_at=?, rev=rev+1 WHERE id=? AND owner_id=?",
            (self._clock.now().isoformat(), routine_id, self._owner),
        )
        self._bus.publish(RoutinesChanged())

    def brief_sync(self) -> str:
        """For the assistant's instructions: names and their phrases."""
        rows = self._db.run_sync(
            lambda c: c.execute(
                "SELECT name, phrases FROM routines WHERE owner_id=? AND deleted_at IS NULL"
                " ORDER BY name",
                (self._owner,),
            ).fetchall()
        )
        return "\n".join(
            f"- {name}: " + ", ".join(f"“{p}”" for p in json.loads(phrases))
            for name, phrases in rows
        )
