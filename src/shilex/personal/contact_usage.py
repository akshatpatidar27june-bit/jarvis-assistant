"""Who the user actually reaches: like a phone's "frequent contacts".

Every confirmed message or email adds one use to that phone number / address.
Scores halve after 60 days without contact, so old habits fade. When a name
matches several people (two "Harshil"s), the one the user contacts far more
often is preferred; otherwise the assistant still asks.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import datetime

from shilex.core.clock import Clock
from shilex.personal.contacts import Contact, IdentityKind, number_key
from shilex.storage.database import Database

HALF_LIFE_DAYS = 60.0
PREFER_MIN_SCORE = 2.5  # roughly three recent messages
PREFER_RATIO = 3.0  # ...and at least three times the runner-up


def identity_key(kind: IdentityKind, value: str) -> str:
    if kind is IdentityKind.EMAIL:
        return f"email:{value.strip().lower()}"
    key = number_key(value)
    return f"phone:{key}" if key else ""


def contact_keys(contact: Contact) -> set[str]:
    return {
        key
        for kind, values in contact.identities.items()
        for value in values
        if (key := identity_key(kind, value))
    }


class ContactUsage:
    def __init__(self, db: Database, owner_id: str, clock: Clock) -> None:
        self._db = db
        self._owner = owner_id
        self._clock = clock

    def _decayed(self, score: float, last_used_at: str) -> float:
        days = (self._clock.now() - datetime.fromisoformat(last_used_at)).total_seconds() / 86400
        factor: float = 0.5 ** (max(0.0, days) / HALF_LIFE_DAYS)
        return float(score) * factor

    async def record(self, kind: IdentityKind, value: str) -> None:
        key = identity_key(kind, value)
        if not key:
            return
        row = await self._db.fetch_one(
            "SELECT score, last_used_at FROM contact_usage WHERE owner_id=? AND identity=?",
            (self._owner, key),
        )
        score = (self._decayed(row[0], row[1]) if row else 0.0) + 1.0
        await self._db.execute(
            "INSERT INTO contact_usage(owner_id, identity, score, uses, last_used_at)"
            " VALUES (?,?,?,1,?) ON CONFLICT(owner_id, identity) DO UPDATE SET"
            " score=excluded.score, uses=uses+1, last_used_at=excluded.last_used_at",
            (self._owner, key, score, self._clock.now().isoformat()),
        )

    async def scores(self, keys: Iterable[str]) -> dict[str, float]:
        wanted = sorted(set(keys))
        if not wanted:
            return {}
        marks = ",".join("?" * len(wanted))
        rows = await self._db.fetch_all(
            f"SELECT identity, score, last_used_at FROM contact_usage"  # noqa: S608
            f" WHERE owner_id=? AND identity IN ({marks})",
            (self._owner, *wanted),
        )
        return {row[0]: self._decayed(row[1], row[2]) for row in rows}

    async def frequent(self, contacts: Sequence[Contact]) -> dict[str, float]:
        """Contact id -> how often the user reaches them (all their numbers/emails)."""
        keys = {c.id: contact_keys(c) for c in contacts}
        scores = await self.scores(k for ks in keys.values() for k in ks)
        return {cid: sum(scores.get(k, 0.0) for k in ks) for cid, ks in keys.items()}

    async def prefer(self, candidates: Sequence[Contact]) -> Contact | None:
        """The clear favourite among people with the same name, if there is one."""
        if len(candidates) < 2:
            return None
        by_id = await self.frequent(candidates)
        ranked = sorted(candidates, key=lambda c: by_id.get(c.id, 0.0), reverse=True)
        return ranked[0] if _dominant([by_id.get(c.id, 0.0) for c in ranked]) else None

    async def prefer_number(self, numbers: Sequence[str]) -> str | None:
        """The clear favourite among one person's numbers, if there is one."""
        if len(numbers) < 2:
            return None
        keyed = {n: identity_key(IdentityKind.PHONE, n) for n in numbers}
        scores = await self.scores(keyed.values())
        ranked = sorted(numbers, key=lambda n: scores.get(keyed[n], 0.0), reverse=True)
        values = [scores.get(keyed[n], 0.0) for n in ranked]
        return ranked[0] if _dominant(values) else None


def _dominant(sorted_scores: list[float]) -> bool:
    top = sorted_scores[0]
    second = sorted_scores[1] if len(sorted_scores) > 1 else 0.0
    return top >= PREFER_MIN_SCORE and top >= PREFER_RATIO * second
