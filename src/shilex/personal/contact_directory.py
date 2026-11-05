"""The Contacts page: one list of everyone the assistant can reach.

JARVIS's own contacts (with the user's nicknames) are merged with the local
copy of Google Contacts; the same person in both shows once. Frequent
contacts come first.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, ClassVar

from shilex.core.events import EventPayload
from shilex.personal.contact_usage import ContactUsage, contact_keys
from shilex.personal.contacts import Contact, ContactBook, IdentityKind, normalise_name

MAX_ITEMS = 300


class ContactsChanged(EventPayload):
    event_type: ClassVar[str] = "contacts.changed"


def _row(contact: Contact, source: str, frequency: float) -> dict[str, Any]:
    return {
        "id": contact.id,
        "name": contact.name,
        "nicknames": contact.aliases,
        "phones": [
            *contact.identities.get(IdentityKind.WHATSAPP, []),
            *contact.identities.get(IdentityKind.PHONE, []),
        ],
        "emails": contact.identities.get(IdentityKind.EMAIL, []),
        "source": source,
        "frequent": frequency >= 1.0,
        "score": round(frequency, 2),
    }


def _matches(contact: Contact, query: str) -> bool:
    if not query:
        return True
    haystack = " ".join(
        [contact.name, *contact.aliases, *(v for vs in contact.identities.values() for v in vs)]
    )
    digits = "".join(ch for ch in query if ch.isdigit())
    if len(digits) >= 3 and digits in "".join(ch for ch in haystack if ch.isdigit()):
        return True
    return normalise_name(query) in normalise_name(haystack)


async def directory(
    book: ContactBook, google: Sequence[Contact], usage: ContactUsage | None, query: str = ""
) -> list[dict[str, Any]]:
    own = await book.all()
    own_keys = set().union(*(contact_keys(c) for c in own)) if own else set()
    merged: list[tuple[Contact, str]] = [(c, "own") for c in own]
    merged += [(c, "google") for c in google if not (contact_keys(c) & own_keys)]
    merged = [(c, s) for c, s in merged if _matches(c, query.strip())]
    scores = await usage.frequent([c for c, _ in merged]) if usage is not None else {}
    merged.sort(key=lambda cs: (-scores.get(cs[0].id, 0.0), cs[0].name.lower()))
    return [_row(c, s, scores.get(c.id, 0.0)) for c, s in merged[:MAX_ITEMS]]


async def add_nickname(
    book: ContactBook, google: Sequence[Contact], contact_id: str, nickname: str
) -> str | None:
    """Give someone a nickname ("Papa", "KP"). For a Google contact this saves a
    JARVIS contact with their details, so the nickname always wins."""
    nickname = nickname.strip()
    if not nickname:
        return "Type a nickname."
    target = await book.get(contact_id) if not contact_id.startswith("google:") else None
    if target is None:
        source = next((c for c in google if c.id == contact_id), None)
        if source is None:
            return "That contact isn't available any more."
        keys = contact_keys(source)
        target = next((c for c in await book.all() if contact_keys(c) & keys), None)
        if target is None:
            await book.save(
                source.name,
                aliases=[*source.aliases, nickname],
                phones=source.identities.get(IdentityKind.PHONE, []),
                emails=source.identities.get(IdentityKind.EMAIL, []),
            )
            return None
    await book.save(target.name, contact_id=target.id, aliases=[*target.aliases, nickname])
    return None
