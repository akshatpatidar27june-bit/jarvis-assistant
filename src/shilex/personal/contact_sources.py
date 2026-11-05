"""Combine several read-only address books (Google Contacts, Mac Contacts…)."""

from __future__ import annotations

import logging
import sys
from collections.abc import Callable, Sequence

from shilex.personal.contacts import Contact, ContactSource, IdentityKind

log = logging.getLogger(__name__)


class CombinedSource:
    name = "Address books"

    def __init__(self, sources: Sequence[ContactSource]) -> None:
        self.sources = list(sources)

    def search(self, name: str) -> list[Contact]:
        merged: list[Contact] = []
        seen: set[str] = set()
        for source in self.sources:
            try:
                found = source.search(name)
            except Exception:
                log.exception("contact source %s failed", source.name)
                continue
            for contact in found:
                keys = {
                    f"{kind.value}:{''.join(ch for ch in value if ch.isalnum()).lower()[-10:]}"
                    for kind in (IdentityKind.PHONE, IdentityKind.EMAIL)
                    for value in contact.identities.get(kind, [])
                } or {f"name:{contact.name.lower()}"}
                if keys & seen:
                    continue  # same person in two address books
                seen |= keys
                merged.append(contact)
        return merged

    def problem(self) -> str:
        """Only a problem if no source is usable; then explain each."""
        problems = [f"{s.name}: {p}" for s in self.sources if (p := s.problem())]
        return "; ".join(problems) if len(problems) == len(self.sources) else ""


class SwitchableSource:
    """An address book the user can turn off (Settings → Connections & features)."""

    name = "Address books"

    def __init__(self, inner: ContactSource, enabled: Callable[[], bool]) -> None:
        self.inner = inner
        self._enabled = enabled

    def search(self, name: str) -> list[Contact]:
        return self.inner.search(name) if self._enabled() else []

    def problem(self) -> str:
        if not self._enabled():
            return "the user turned Contacts off in Settings"
        return self.inner.problem()


def address_books(google: ContactSource) -> ContactSource:
    """Read-only address books after JARVIS's own contacts: Google, then Mac."""
    sources: list[ContactSource] = [google]
    if sys.platform == "darwin":
        from shilex.platform.macos.contacts_source import MacContactsSource

        sources.append(MacContactsSource())
    return CombinedSource(sources)
