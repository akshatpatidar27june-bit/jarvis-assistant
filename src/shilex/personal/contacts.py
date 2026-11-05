"""Local contact book with aliases and per-channel identities.

Resolution never guesses: an exact name/alias match wins; otherwise we
collect plausible candidates and report ambiguity when more than one fits.
"""

from __future__ import annotations

import asyncio
import re
import sqlite3
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol

from rapidfuzz import fuzz

from shilex.core.clock import Clock
from shilex.core.ids import new_id
from shilex.storage.database import Database

# Words people add around names when speaking ("Rahul bhai", "Sharma ji").
HONORIFICS = frozenset(
    {
        "bhai",
        "bhaiya",
        "ji",
        "sir",
        "madam",
        "mam",
        "didi",
        "di",
        "bro",
        "uncle",
        "aunty",
        "auntie",
        "sahab",
        "saheb",
    }
)
FUZZY_MIN = 88.0


class IdentityKind(StrEnum):
    EMAIL = "email"
    PHONE = "phone"
    WHATSAPP = "whatsapp"


def normalise_name(text: str) -> str:
    text = re.sub(r"[^\w\s]", " ", text.lower())
    return " ".join(text.split())


def core_name(text: str) -> str:
    """Name without honorifics: 'Rahul bhai' -> 'rahul'."""
    words = [w for w in normalise_name(text).split() if w not in HONORIFICS]
    return " ".join(words)


def number_key(text: str) -> str:
    """Comparable form of a phone number: its last 10 digits (country code and
    trunk prefix ignored). Empty if it's too short to be a phone number."""
    digits = "".join(ch for ch in text if ch.isdigit())
    return digits[-10:] if len(digits) >= 7 else ""


def normalise_phone(text: str) -> str:
    digits = re.sub(r"[^\d+]", "", text)
    return digits if len(re.sub(r"\D", "", digits)) >= 7 else ""


@dataclass
class Contact:
    id: str
    name: str
    notes: str = ""
    aliases: list[str] = field(default_factory=list)
    identities: dict[IdentityKind, list[str]] = field(default_factory=dict)

    def first(self, kind: IdentityKind) -> str | None:
        values = self.identities.get(kind) or []
        return values[0] if values else None

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
            "aliases": self.aliases,
            "notes": self.notes,
            "identities": {k.value: v for k, v in self.identities.items()},
        }


class Match(StrEnum):
    FOUND = "found"
    AMBIGUOUS = "ambiguous"
    NOT_FOUND = "not_found"


def _having(people: list[Contact], need: IdentityKind | None) -> list[Contact]:
    return people if need is None else [p for p in people if p.identities.get(need)]


def match_people(people: Sequence[Contact], query: str) -> list[Contact]:
    """People whose name or alias fits what the user said: exact, then word, then all
    words, then fuzzy. A few digits ("682") match numbers ending in them, else anywhere."""
    digits = query.replace(" ", "").removeprefix("+")
    if digits.isdigit() and 3 <= len(digits) <= 6:
        ending = [p for p in people if any(_digits(n).endswith(digits) for n in _all_numbers(p))]
        return ending or [p for p in people if any(digits in _digits(n) for n in _all_numbers(p))]
    full, bare = normalise_name(query), core_name(query)
    if not bare and not full:
        return []

    def names(p: Contact) -> list[str]:
        return [normalise_name(a) for a in [p.name, *p.aliases]]

    exact = [p for p in people if full in names(p)]
    if not exact and bare != full:
        # Honorifics are stripped from what the user said only, never from saved
        # aliases: an alias "Rahul bhai" must not turn every "Rahul" into a match.
        exact = [p for p in people if bare in names(p)]
    if exact:
        return exact
    partial = [
        p
        for p in people
        if bare and any(bare in n.split() or n.startswith(bare + " ") for n in names(p))
    ]
    if partial:
        return partial
    # Every word said appears in the name: "Kevin Studio" -> "Kevin Patel (Studio)".
    said = bare.split()
    if len(said) > 1:
        every = [p for p in people if any(set(said) <= set(n.split()) for n in names(p))]
        if every:
            return every
    return [p for p in people if any(fuzz.ratio(bare, core_name(n)) >= FUZZY_MIN for n in names(p))]


def _digits(text: str) -> str:
    return "".join(ch for ch in text if ch.isdigit())


def _all_numbers(p: Contact) -> list[str]:
    return [*p.identities.get(IdentityKind.PHONE, []), *p.identities.get(IdentityKind.WHATSAPP, [])]


@dataclass(frozen=True)
class Resolution:
    kind: Match
    contact: Contact | None = None
    candidates: tuple[Contact, ...] = ()
    # Several people matched, but the user contacts this one far more often.
    by_usage: bool = False

    def usage_note(self, query: str) -> str:
        others = len(self.candidates) - 1
        if not self.by_usage or self.contact is None or others < 1:
            return ""
        return (
            f"Picked {self.contact.name}: the “{query}” you contact most "
            f"({others} other match{'es' if others > 1 else ''})."
        )


class ContactSource(Protocol):
    """Read-only external address book (e.g. macOS Contacts)."""

    name: str

    def search(self, name: str) -> list[Contact]: ...

    def problem(self) -> str: ...


class Usage(Protocol):
    async def prefer(self, candidates: Sequence[Contact]) -> Contact | None: ...
    async def prefer_number(self, numbers: Sequence[str]) -> str | None: ...
    async def record(self, kind: IdentityKind, value: str) -> None: ...


class ContactBook:
    def __init__(
        self,
        db: Database,
        owner_id: str,
        clock: Clock,
        external: ContactSource | None = None,
        *,
        usage: Usage | None = None,
        on_miss: Callable[[], Awaitable[bool]] | None = None,
    ) -> None:
        self._db = db
        self._owner = owner_id
        self._clock = clock
        self.external = external
        self.usage = usage
        # Called when nobody matches (e.g. pull fresh Google Contacts); True = retry.
        self._on_miss = on_miss

    # -- writes -----------------------------------------------------------------

    async def save(
        self,
        name: str,
        *,
        contact_id: str | None = None,
        aliases: list[str] | None = None,
        emails: list[str] | None = None,
        phones: list[str] | None = None,
        whatsapp: list[str] | None = None,
        notes: str | None = None,
    ) -> Contact:
        now = self._clock.now().isoformat()
        cid = contact_id or new_id("ct")

        def write(conn: sqlite3.Connection) -> None:
            with conn:
                conn.execute("BEGIN")
                if contact_id:
                    conn.execute(
                        "UPDATE contacts SET display_name=?, notes=COALESCE(?, notes),"
                        " updated_at=?,"
                        " rev=rev+1 WHERE id=? AND owner_id=? AND deleted_at IS NULL",
                        (name, notes, now, cid, self._owner),
                    )
                else:
                    conn.execute(
                        "INSERT INTO contacts(id, owner_id, display_name, notes, created_at,"
                        " updated_at)"
                        " VALUES (?,?,?,?,?,?)",
                        (cid, self._owner, name, notes or "", now, now),
                    )
                for alias in {name, *(aliases or [])}:
                    norm = normalise_name(alias)
                    if norm:
                        conn.execute(
                            "INSERT OR IGNORE INTO contact_aliases(contact_id, alias, normalized)"
                            " VALUES (?,?,?)",
                            (cid, alias.strip(), norm),
                        )
                for kind, values in (
                    (IdentityKind.EMAIL, emails),
                    (IdentityKind.PHONE, phones),
                    (IdentityKind.WHATSAPP, whatsapp),
                ):
                    for raw in values or []:
                        value = (
                            raw.strip().lower()
                            if kind is IdentityKind.EMAIL
                            else normalise_phone(raw)
                        )
                        if value:
                            conn.execute(
                                "INSERT OR IGNORE INTO contact_identities(contact_id, kind, value)"
                                " VALUES (?,?,?)",
                                (cid, kind.value, value),
                            )

        await self._db.run(write)
        contact = await self.get(cid)
        assert contact is not None
        return contact

    async def remove_alias(self, contact_id: str, alias: str) -> None:
        await self._db.execute(
            "DELETE FROM contact_aliases WHERE contact_id=? AND normalized=?"
            " AND normalized != (SELECT lower(display_name) FROM contacts WHERE id=?)",
            (contact_id, normalise_name(alias), contact_id),
        )

    async def delete(self, contact_id: str) -> None:
        await self._db.execute(
            "UPDATE contacts SET deleted_at=?, rev=rev+1 WHERE id=? AND owner_id=?",
            (self._clock.now().isoformat(), contact_id, self._owner),
        )

    # -- reads ------------------------------------------------------------------

    async def get(self, contact_id: str) -> Contact | None:
        contacts = await self._load("c.id = ?", (contact_id,))
        return contacts[0] if contacts else None

    async def all(self) -> list[Contact]:
        return await self._load("1=1", ())

    async def by_identity(self, kind: IdentityKind, value: str) -> Contact | None:
        rows = await self._db.fetch_all(
            "SELECT contact_id FROM contact_identities WHERE kind=? AND value=?",
            (kind.value, value.strip().lower()),
        )
        for row in rows:
            contact = await self.get(row[0])
            if contact is not None:
                return contact
        return None

    async def owner_of_number(self, number: str) -> Contact | None:
        """Whose phone number this is: JARVIS's own contacts first, then the
        external address book. None means it isn't saved anywhere."""
        key = number_key(number)
        if not key:
            return None

        def owns(contact: Contact) -> bool:
            numbers = [
                *contact.identities.get(IdentityKind.PHONE, []),
                *contact.identities.get(IdentityKind.WHATSAPP, []),
            ]
            return any(number_key(n) == key for n in numbers)

        local = next((c for c in await self.all() if owns(c)), None)
        if local is not None or self.external is None:
            return local
        for query in dict.fromkeys((key, "".join(ch for ch in number if ch.isdigit()))):
            found = await asyncio.to_thread(self.external.search, query)
            match = next((c for c in found if owns(c)), None)
            if match is not None:
                return match
        return None

    def lookup_problem(self) -> str:
        """Why the external address book can't help right now ('' if it can)."""
        return self.external.problem() if self.external is not None else ""

    async def resolve(self, query: str, need: IdentityKind | None = None) -> Resolution:
        """Find who the user means: JARVIS's own contacts (with aliases) first, then
        the external address book. ``need`` limits to contacts with that identity.
        Among several matches, a clear favourite (by past contact) is picked."""
        found = await self._lookup(query, need)
        if found.kind is Match.NOT_FOUND and self._on_miss is not None and await self._on_miss():
            found = await self._lookup(query, need)
        if found.kind is Match.AMBIGUOUS and self.usage is not None:
            favourite = await self.usage.prefer(found.candidates)
            if favourite is not None:
                return Resolution(Match.FOUND, favourite, found.candidates, by_usage=True)
        return found

    async def _lookup(self, query: str, need: IdentityKind | None) -> Resolution:
        local = self._decide(match_people(_having(await self.all(), need), query))
        if local.kind is not Match.NOT_FOUND or self.external is None:
            return local
        found = await asyncio.to_thread(self.external.search, query)
        if not found and core_name(query) and core_name(query) != normalise_name(query):
            found = await asyncio.to_thread(self.external.search, core_name(query))
        found = _having(found, need)
        if not found:
            return local
        narrowed = self._decide(match_people(found, query))
        return narrowed if narrowed.kind is not Match.NOT_FOUND else self._decide(found)

    @staticmethod
    def _decide(candidates: list[Contact]) -> Resolution:
        unique = list({c.id: c for c in candidates}.values())
        if not unique:
            return Resolution(Match.NOT_FOUND)
        if len(unique) == 1:
            return Resolution(Match.FOUND, unique[0], (unique[0],))
        return Resolution(Match.AMBIGUOUS, None, tuple(unique[:6]))

    async def _load(self, where: str, params: tuple[object, ...]) -> list[Contact]:
        def read(conn: sqlite3.Connection) -> list[Contact]:
            rows = conn.execute(
                f"SELECT c.id, c.display_name, c.notes FROM contacts c WHERE {where}"  # noqa: S608
                " AND c.owner_id = ? AND c.deleted_at IS NULL ORDER BY c.display_name",
                (*params, self._owner),
            ).fetchall()
            result = []
            for cid, name, notes in rows:
                contact = Contact(cid, name, notes)
                contact.aliases = [
                    a
                    for (a,) in conn.execute(
                        "SELECT alias FROM contact_aliases WHERE contact_id=? ORDER BY alias",
                        (cid,),
                    )
                    if a != name
                ]
                for kind, value in conn.execute(
                    "SELECT kind, value FROM contact_identities WHERE contact_id=?", (cid,)
                ):
                    contact.identities.setdefault(IdentityKind(kind), []).append(value)
                result.append(contact)
            return result

        return await self._db.run(read)
