"""Pairing phones: one-time codes (shown as a QR code) become device tokens.

* A pairing code is random, single-use, valid for 5 minutes, and only ever
  travels inside the QR code's URL fragment (never sent to a server log).
* Redeeming it creates a device with a random 256-bit token. The phone keeps
  the token; JARVIS stores only its SHA-256, so a stolen database can't be
  used to pose as a phone.
* Devices can be removed at any time; their token stops working at once.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from collections.abc import Callable
from dataclasses import dataclass

from shilex.core.clock import Clock
from shilex.core.ids import new_id
from shilex.storage.database import Database

CODE_TTL_S = 300.0
MAX_FAILED_REDEEMS = 10  # per code window; then all open codes are dropped


@dataclass(frozen=True)
class Device:
    id: str
    name: str
    created_at: str
    last_seen_at: str | None


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


class Pairing:
    def __init__(self, db: Database, owner_id: str, clock: Clock, now: Callable[[], float]) -> None:
        self._db = db
        self._owner = owner_id
        self._clock = clock
        self._now = now  # monotonic seconds
        self._codes: dict[str, float] = {}  # code -> expiry
        self._failed = 0

    # -- codes ----------------------------------------------------------------

    def new_code(self) -> str:
        code = secrets.token_urlsafe(18)
        self._codes = {c: t for c, t in self._codes.items() if t > self._now()}
        self._codes[code] = self._now() + CODE_TTL_S
        self._failed = 0
        return code

    async def redeem(self, code: str, name: str) -> str | None:
        """A fresh device token, or None if the code is wrong/expired/used."""
        now = self._now()
        match = next(
            (c for c, exp in self._codes.items() if exp > now and hmac.compare_digest(c, code)),
            None,
        )
        if match is None:
            self._failed += 1
            if self._failed >= MAX_FAILED_REDEEMS:
                self._codes.clear()  # someone is guessing; make them re-show the QR
            return None
        del self._codes[match]
        token = secrets.token_urlsafe(32)
        await self._db.execute(
            "INSERT INTO paired_devices(id, owner_id, name, token_hash, created_at)"
            " VALUES (?,?,?,?,?)",
            (new_id("dev"), self._owner, name.strip()[:60] or "Phone", _hash(token),
             self._clock.now().isoformat()),
        )  # fmt: skip
        return token

    # -- devices ----------------------------------------------------------------

    async def verify(self, token: str) -> Device | None:
        row = await self._db.fetch_one(
            "SELECT id, name, created_at, last_seen_at FROM paired_devices"
            " WHERE token_hash=? AND owner_id=? AND revoked_at IS NULL",
            (_hash(token), self._owner),
        )
        if row is None:
            return None
        await self._db.execute(
            "UPDATE paired_devices SET last_seen_at=? WHERE id=?",
            (self._clock.now().isoformat(), row[0]),
        )
        return Device(row[0], row[1], row[2], row[3])

    async def devices(self) -> list[Device]:
        rows = await self._db.fetch_all(
            "SELECT id, name, created_at, last_seen_at FROM paired_devices"
            " WHERE owner_id=? AND revoked_at IS NULL ORDER BY created_at",
            (self._owner,),
        )
        return [Device(r[0], r[1], r[2], r[3]) for r in rows]

    async def revoke(self, device_id: str) -> None:
        await self._db.execute(
            "UPDATE paired_devices SET revoked_at=? WHERE id=? AND owner_id=?",
            (self._clock.now().isoformat(), device_id, self._owner),
        )
