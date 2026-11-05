"""Read-only search of the user's Google Contacts (People API).

Implements the ContactSource protocol. Synchronous by design (called from a
worker thread by ContactBook). Uses ``people:searchContacts``, which needs a
one-off empty "warm-up" query before results are reliable.
"""

from __future__ import annotations

import logging
import threading
from typing import Any

import httpx

from shilex.core.errors import ShilexError
from shilex.integrations.google.auth import SCOPE_CONTACTS, GoogleSession
from shilex.personal.contacts import Contact, IdentityKind

log = logging.getLogger(__name__)

SEARCH_URL = "https://people.googleapis.com/v1/people:searchContacts"
READ_MASK = "names,nicknames,phoneNumbers,emailAddresses"


class GoogleContactsSource:
    name = "Google Contacts"

    def __init__(self, auth: GoogleSession, transport: httpx.BaseTransport | None = None) -> None:
        self._auth = auth
        self._transport = transport
        self._warmed = False
        self._lock = threading.Lock()
        self._last_error = ""

    def _setup_problem(self) -> str:
        if not self._auth.is_connected():
            return "Google isn't connected (Connections → Google account)"
        if SCOPE_CONTACTS not in self._auth.granted_scopes():
            return (
                "Google Contacts access isn't granted yet "
                "(Connections → Google account → Reconnect)"
            )
        return ""

    def problem(self) -> str:
        return self._setup_problem() or self._last_error

    def search(self, name: str) -> list[Contact]:
        if not name.strip() or self._setup_problem():
            return []
        try:
            token = self._auth.access_token_sync()
        except ShilexError as exc:
            self._last_error = exc.user_message
            return []
        headers = {"Authorization": f"Bearer {token}"}
        with httpx.Client(timeout=10, transport=self._transport) as client:
            with self._lock:
                if not self._warmed:
                    client.get(
                        SEARCH_URL, params={"query": "", "readMask": READ_MASK}, headers=headers
                    )
                    self._warmed = True
            resp = client.get(
                SEARCH_URL,
                params={"query": name.strip(), "readMask": READ_MASK, "pageSize": 20},
                headers=headers,
            )
        if resp.status_code == 403:
            self._last_error = (
                "the Google People API is disabled in the Google Cloud project that owns "
                "the OAuth client (enable it there; it can take a few minutes)"
            )
            log.warning("google contacts: 403 (API disabled or scope missing)")
            return []
        if resp.status_code >= 400:
            log.warning("google contacts: HTTP %s", resp.status_code)
            return []
        self._last_error = ""
        people = [
            p
            for p in (to_contact(r.get("person") or {}) for r in resp.json().get("results") or [])
            if p
        ]
        log.info("google contacts: %d match(es)", len(people))
        return people


def to_contact(person: dict[str, Any]) -> Contact | None:
    names = person.get("names") or []
    nicknames = [n.get("value", "") for n in person.get("nicknames") or [] if isinstance(n, dict)]
    display = ""
    if isinstance(names, list) and names and isinstance(names[0], dict):
        display = str(names[0].get("displayName", ""))
    display = display or (nicknames[0] if nicknames else "")
    if not display:
        return None
    contact = Contact(id=f"google:{person.get('resourceName', display)}", name=display)
    contact.aliases.extend(n for n in nicknames if n and n != display)
    phones = [
        str(p.get("canonicalForm") or p.get("value"))
        for p in person.get("phoneNumbers") or []
        if isinstance(p, dict) and (p.get("canonicalForm") or p.get("value"))
    ]
    emails = [
        str(e.get("value")).lower()
        for e in person.get("emailAddresses") or []
        if isinstance(e, dict) and e.get("value")
    ]
    if phones:
        contact.identities[IdentityKind.PHONE] = phones
    if emails:
        contact.identities[IdentityKind.EMAIL] = emails
    return contact
