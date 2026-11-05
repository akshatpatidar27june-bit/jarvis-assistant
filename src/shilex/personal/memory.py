"""Local long-term memory.

Retrieval is selective: the model searches memory with a tool when a request
needs it; only a few pinned preferences go into the session instructions.
Near-duplicate saves update the existing memory instead of piling up.
"""

from __future__ import annotations

import re
import sqlite3
import unicodedata
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, ClassVar

from rapidfuzz import fuzz

from shilex.core.clock import Clock
from shilex.core.events import EventBus, EventPayload
from shilex.core.ids import new_id
from shilex.storage.database import Database

DUPLICATE_MIN = 90.0
PINNED_CHAR_BUDGET = 1200
_STOP = frozenset(
    {
        "the",
        "a",
        "an",
        "is",
        "are",
        "my",
        "me",
        "i",
        "to",
        "of",
        "and",
        "what",
        "kya",
        "hai",
        "hain",
        "ka",
        "ki",
        "ke",
        "mera",
        "meri",
        "mere",
        "main",
        "mujhe",
        "ko",
        "se",
        "mein",
        "batao",
        "do",
    }
)


class Category(StrEnum):
    PREFERENCE = "preference"
    FACT = "fact"
    PERSON = "person"
    ROUTINE = "routine"


class MemoryChanged(EventPayload):
    event_type: ClassVar[str] = "memory.changed"


@dataclass(frozen=True)
class Memory:
    id: str
    content: str
    category: Category
    pinned: bool
    created_at: str
    updated_at: str
    use_count: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "content": self.content,
            "category": self.category.value,
            "pinned": self.pinned,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "use_count": self.use_count,
        }


_SECRET_HINTS = re.compile(
    r"(?i)\b(password|passcode|pin|otp|cvv|api[ _-]?key|secret|token)\b|"
    r"\b(?:\d[ -]?){13,19}\b|AIza[0-9A-Za-z_\-]{20,}|GOCSPX-|ya29\.|1//0"
)


def looks_secret(text: str) -> bool:
    """Memory must never hold credentials, OTPs or card numbers."""
    return bool(_SECRET_HINTS.search(text))


def _words(text: str) -> list[str]:
    """Split into words keeping combining marks (Devanagari vowel signs aren't \\w)."""
    cleaned = "".join(ch if unicodedata.category(ch)[0] in "LMN" else " " for ch in text)
    return cleaned.split()


def _fts_query(text: str) -> str:
    words = [w for w in _words(text.lower()) if w not in _STOP and len(w) > 1]
    # Prefix match each word; OR so any overlap counts (bm25 ranks the best).
    return " OR ".join(f'"{w}"*' for w in words[:12])


class MemoryStore:
    def __init__(self, db: Database, owner_id: str, clock: Clock, bus: EventBus | None = None):
        self._db = db
        self._owner = owner_id
        self._clock = clock
        self._bus = bus

    async def save(
        self, content: str, category: Category = Category.FACT, pinned: bool = False
    ) -> tuple[Memory, bool]:
        """Returns (memory, created). Near-duplicates update the existing row."""
        content = " ".join(content.split())
        for existing in await self.search(content, limit=5):
            if fuzz.token_set_ratio(existing.content.lower(), content.lower()) >= DUPLICATE_MIN:
                updated = await self.update(
                    existing.id,
                    content=content,
                    category=category,
                    pinned=pinned or existing.pinned,
                )
                assert updated is not None
                return updated, False
        now = self._clock.now().isoformat()
        memory_id = new_id("mem")
        await self._db.execute(
            "INSERT INTO memories(id, owner_id, content, category, pinned, created_at, updated_at)"
            " VALUES (?,?,?,?,?,?,?)",
            (memory_id, self._owner, content, category.value, int(pinned), now, now),
        )
        self._changed()
        memory = await self.get(memory_id)
        assert memory is not None
        return memory, True

    async def update(
        self,
        memory_id: str,
        *,
        content: str | None = None,
        category: Category | None = None,
        pinned: bool | None = None,
    ) -> Memory | None:
        sets: list[str] = []
        params: list[object] = []
        if content is not None:
            sets.append("content=?")
            params.append(" ".join(content.split()))
        if category is not None:
            sets.append("category=?")
            params.append(category.value)
        if pinned is not None:
            sets.append("pinned=?")
            params.append(int(pinned))
        if sets:
            sets += ["updated_at=?", "rev=rev+1"]
            params += [self._clock.now().isoformat(), memory_id, self._owner]
            await self._db.execute(
                f"UPDATE memories SET {', '.join(sets)} WHERE id=? AND owner_id=?",  # noqa: S608
                params,
            )
            self._changed()
        return await self.get(memory_id)

    async def delete(self, memory_id: str) -> bool:
        def run(conn: sqlite3.Connection) -> bool:
            cur = conn.execute(
                "DELETE FROM memories WHERE id=? AND owner_id=?", (memory_id, self._owner)
            )
            return cur.rowcount > 0

        deleted = await self._db.run(run)
        if deleted:
            self._changed()
        return deleted

    async def get(self, memory_id: str) -> Memory | None:
        rows = await self._select("m.id = ?", (memory_id,))
        return rows[0] if rows else None

    async def all(self) -> list[Memory]:
        return await self._select("1=1", (), order="m.pinned DESC, m.updated_at DESC")

    async def pinned(self) -> list[Memory]:
        return await self._select("m.pinned = 1", (), order="m.updated_at DESC")

    async def search(self, text: str, limit: int = 5, mark_used: bool = False) -> list[Memory]:
        query = _fts_query(text)
        if not query:
            return []

        def run(conn: sqlite3.Connection) -> list[str]:
            return [
                r[0]
                for r in conn.execute(
                    "SELECT m.id FROM memories_fts f JOIN memories m ON m.rowid = f.rowid"
                    " WHERE memories_fts MATCH ? AND m.owner_id = ?"
                    " ORDER BY bm25(memories_fts) LIMIT ?",
                    (query, self._owner, limit),
                )
            ]

        ids = await self._db.run(run)
        found = [m for m in [await self.get(i) for i in ids] if m is not None]
        if mark_used and found:
            now = self._clock.now().isoformat()
            await self._db.run(
                lambda c: c.executemany(
                    "UPDATE memories SET use_count=use_count+1, last_used_at=? WHERE id=?",
                    [(now, m.id) for m in found],
                )
            )
        return found

    def pinned_brief_sync(self) -> str:
        """For building session instructions (tiny query, called on connect)."""
        rows = self._db.run_sync(
            lambda c: c.execute(
                "SELECT content FROM memories WHERE owner_id=? AND pinned=1"
                " ORDER BY updated_at DESC",
                (self._owner,),
            ).fetchall()
        )
        lines, used = [], 0
        for (content,) in rows:
            if used + len(content) > PINNED_CHAR_BUDGET:
                break
            lines.append(f"- {content}")
            used += len(content)
        return "\n".join(lines)

    async def pinned_brief(self) -> str:
        """Pinned preferences for session instructions, within a small budget."""
        lines, used = [], 0
        for memory in await self.pinned():
            if used + len(memory.content) > PINNED_CHAR_BUDGET:
                break
            lines.append(f"- {memory.content}")
            used += len(memory.content)
        return "\n".join(lines)

    async def _select(
        self, where: str, params: tuple[object, ...], order: str = "m.updated_at DESC"
    ) -> list[Memory]:
        def run(conn: sqlite3.Connection) -> list[Memory]:
            rows = conn.execute(
                "SELECT m.id, m.content, m.category, m.pinned, m.created_at, m.updated_at,"  # noqa: S608
                f" m.use_count FROM memories m WHERE {where} AND m.owner_id = ? ORDER BY {order}",
                (*params, self._owner),
            ).fetchall()
            return [Memory(r[0], r[1], Category(r[2]), bool(r[3]), r[4], r[5], r[6]) for r in rows]

        return await self._db.run(run)

    def _changed(self) -> None:
        if self._bus is not None:
            self._bus.publish(MemoryChanged())
