"""Keep a local copy of the user's Google Contacts, refreshed in the background.

Google has no push for contacts, so this uses the People API change feed: one
full download, then every couple of minutes a sync-token request that returns
only what changed (added, edited, deleted). A phone edit usually shows up here
within a few minutes. The copy lives only in the local database and is wiped
when Google is disconnected. Read-only: nothing is ever written to Google.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Callable, Sequence
from typing import Any, ClassVar

import httpx

from shilex.core.clock import Clock
from shilex.core.events import EventBus, EventPayload
from shilex.integrations.google.auth import SCOPE_CONTACTS, GoogleSession
from shilex.integrations.google.contacts import to_contact
from shilex.personal.contacts import Contact, ContactSource, IdentityKind, match_people, number_key
from shilex.storage.database import Database
from shilex.storage.repositories import MetaStore

log = logging.getLogger(__name__)

CONNECTIONS_URL = "https://people.googleapis.com/v1/people/me/connections"
PERSON_FIELDS = "names,nicknames,phoneNumbers,emailAddresses,metadata"
SYNC_INTERVAL_S = 120.0
MISS_COOLDOWN_S = 20.0
TOKEN_KEY = "google.contacts.sync_token"  # noqa: S105 (a meta key name, not a secret)
SYNCED_KEY = "google.contacts.synced_at"
ACCOUNT_KEY = "google.contacts.account"


class ContactsSynced(EventPayload):
    event_type: ClassVar[str] = "contacts.synced"

    total: int
    synced_at: str = ""
    problem: str = ""


class GoogleContactsMirror:
    """A ContactSource backed by the local copy (falls back to live search until
    the first sync has finished)."""

    name = "Google Contacts"

    def __init__(
        self,
        auth: GoogleSession,
        db: Database,
        meta: MetaStore,
        owner_id: str,
        clock: Clock,
        bus: EventBus,
        live: ContactSource,
        transport: httpx.AsyncBaseTransport | None = None,
        enabled: Callable[[], bool] = lambda: True,
    ) -> None:
        self._auth = auth
        self._db = db
        self._meta = meta
        self._owner = owner_id
        self._clock = clock
        self._bus = bus
        self._live = live
        self._transport = transport
        self._enabled = enabled
        self._people: list[Contact] = []
        self._ready = False  # the local copy is complete
        self._problem = ""
        self._lock = asyncio.Lock()
        self._wake = asyncio.Event()
        self._last_attempt = -1e9

    # -- ContactSource (called from worker threads) -------------------------

    def search(self, query: str) -> list[Contact]:
        if not self._enabled():
            return []
        if not self._ready:
            return self._live.search(query)
        people = self._people
        key = number_key(query) if sum(ch.isdigit() for ch in query) >= 7 else ""
        if key:
            return [p for p in people if any(number_key(n) == key for n in _numbers(p))]
        return match_people(people, query)

    def problem(self) -> str:
        return self._live.problem() or self._problem

    # -- state --------------------------------------------------------------

    def all(self) -> list[Contact]:
        return list(self._people)

    @property
    def synced_at(self) -> str:
        return self._meta.get_sync(SYNCED_KEY) or ""

    def describe(self) -> str:
        """For the assistant: '637 contacts, last synced 2026-10-08T22:39…' or ''."""
        if not self.synced_at:
            return "downloading now" if self._usable() else ""
        return f"{len(self._people)} contacts, last synced {self.synced_at[:16]}"

    def _usable(self) -> bool:
        return (
            self._enabled()
            and self._auth.is_connected()
            and SCOPE_CONTACTS in self._auth.granted_scopes()
        )

    async def load(self) -> None:
        rows = await self._db.fetch_all(
            "SELECT resource_name, display_name, data FROM google_contacts WHERE owner_id=?",
            (self._owner,),
        )
        self._people = sorted((_from_row(r[0], r[1], r[2]) for r in rows), key=lambda c: c.name)
        self._ready = bool(self.synced_at)

    # -- syncing ------------------------------------------------------------

    def request_sync(self) -> None:
        self._wake.set()

    async def sync_on_miss(self) -> bool:
        """Someone wasn't found: maybe they were just added. Sync now (rate-limited)."""
        loop = asyncio.get_running_loop()
        if not self._usable() or loop.time() - self._last_attempt < MISS_COOLDOWN_S:
            return False
        return await self.sync() > 0

    async def sync(self) -> int:
        """Pull changes; returns how many people changed."""
        async with self._lock:
            self._last_attempt = asyncio.get_running_loop().time()
            if not self._usable():
                return 0
            account = self._auth.email or ""  # "" until the account's address is known
            stored = self._meta.get_sync(ACCOUNT_KEY) or ""
            if account and stored and account != stored:
                # Contacts now come from another Google account: start over.
                await self._db.execute(
                    "DELETE FROM google_contacts WHERE owner_id=?", (self._owner,)
                )
                self._meta.set_sync(TOKEN_KEY, "")
                self._meta.set_sync(ACCOUNT_KEY, account)
            elif account and not stored:
                self._meta.set_sync(ACCOUNT_KEY, account)
            token = self._meta.get_sync(TOKEN_KEY) or ""
            try:
                try:
                    people, next_token = await self._fetch(token)
                except _ExpiredToken:
                    log.info("google contacts: sync token expired; full download")
                    token = ""
                    people, next_token = await self._fetch("")
            except _SyncFailed as exc:
                self._problem = str(exc)
                self._publish()
                return 0
            changed = await self._apply(people, full=not token)
            self._meta.set_sync(TOKEN_KEY, next_token)
            self._meta.set_sync(SYNCED_KEY, self._clock.now().isoformat())
            self._problem = ""
            await self.load()
            log.info("google contacts synced: %d changed, %d total", changed, len(self._people))
            self._publish()
            return changed

    async def wipe(self) -> None:
        async with self._lock:
            await self._db.execute("DELETE FROM google_contacts WHERE owner_id=?", (self._owner,))
            self._meta.set_sync(TOKEN_KEY, "")
            self._meta.set_sync(SYNCED_KEY, "")
            self._meta.set_sync(ACCOUNT_KEY, "")
            self._people, self._ready = [], False
            log.info("google contacts: local copy removed")
            self._publish()

    async def run(self) -> None:
        await self.load()
        self._publish()
        while True:
            try:
                if self._usable():
                    await self.sync()
                elif self._people or self.synced_at:
                    await self.wipe()
            except asyncio.CancelledError:
                raise
            except httpx.HTTPError as exc:  # network blips: one line, retried next round
                log.warning("google contacts sync failed: %s", type(exc).__name__)
            except Exception:
                log.exception("google contacts sync failed")
            self._wake.clear()
            try:
                async with asyncio.timeout(SYNC_INTERVAL_S):
                    await self._wake.wait()
            except TimeoutError:
                pass

    # -- internals ------------------------------------------------------------

    async def _fetch(self, sync_token: str) -> tuple[list[dict[str, Any]], str]:
        token = await self._auth.access_token()
        params: dict[str, Any] = {
            "personFields": PERSON_FIELDS,
            "pageSize": 1000,
            "requestSyncToken": "true",
        }
        if sync_token:
            params["syncToken"] = sync_token
        people: list[dict[str, Any]] = []
        next_sync = ""
        async with httpx.AsyncClient(timeout=30, transport=self._transport) as client:
            while True:
                resp = await client.get(
                    CONNECTIONS_URL, params=params, headers={"Authorization": f"Bearer {token}"}
                )
                if sync_token and resp.status_code in (400, 410):
                    raise _ExpiredToken
                if resp.status_code == 403:
                    raise _SyncFailed(
                        "the Google People API is disabled or Contacts access wasn't granted"
                    )
                if resp.status_code >= 400:
                    raise _SyncFailed(f"Google answered HTTP {resp.status_code}")
                data = resp.json()
                people.extend(data.get("connections") or [])
                next_sync = data.get("nextSyncToken") or next_sync
                page = data.get("nextPageToken")
                if not page:
                    return people, next_sync
                params["pageToken"] = page

    async def _apply(self, people: Sequence[dict[str, Any]], full: bool) -> int:
        now = self._clock.now().isoformat()
        owner = self._owner

        def write(conn: Any) -> int:
            changed = 0
            seen: set[str] = set()
            with conn:
                conn.execute("BEGIN")
                for person in people:
                    name = str(person.get("resourceName") or "")
                    if not name:
                        continue
                    seen.add(name)
                    contact = None
                    if not (person.get("metadata") or {}).get("deleted"):
                        contact = to_contact(person)
                    if contact is None:
                        conn.execute("DELETE FROM google_contacts WHERE resource_name=?", (name,))
                    else:
                        conn.execute(
                            "INSERT OR REPLACE INTO google_contacts"
                            "(resource_name, owner_id, display_name, data, updated_at)"
                            " VALUES (?,?,?,?,?)",
                            (name, owner, contact.name, _to_json(contact), now),
                        )
                    changed += 1
                if full:
                    # A full download is the whole truth: drop anything not in it.
                    rows = conn.execute(
                        "SELECT resource_name FROM google_contacts WHERE owner_id=?", (owner,)
                    ).fetchall()
                    for (stale,) in rows:
                        if stale not in seen:
                            conn.execute(
                                "DELETE FROM google_contacts WHERE resource_name=?", (stale,)
                            )
                            changed += 1
            return changed

        return await self._db.run(write)

    def _publish(self) -> None:
        self._bus.publish(
            ContactsSynced(total=len(self._people), synced_at=self.synced_at, problem=self._problem)
        )


class _ExpiredToken(Exception):
    pass


class _SyncFailed(Exception):
    pass


def _numbers(contact: Contact) -> list[str]:
    return [
        *contact.identities.get(IdentityKind.PHONE, []),
        *contact.identities.get(IdentityKind.WHATSAPP, []),
    ]


def _to_json(contact: Contact) -> str:
    return json.dumps(
        {
            "aliases": contact.aliases,
            "phones": contact.identities.get(IdentityKind.PHONE, []),
            "emails": contact.identities.get(IdentityKind.EMAIL, []),
        },
        ensure_ascii=False,
    )


def _from_row(resource_name: str, display_name: str, data: str) -> Contact:
    raw = json.loads(data)
    contact = Contact(id=f"google:{resource_name}", name=display_name)
    contact.aliases = list(raw.get("aliases") or [])
    if raw.get("phones"):
        contact.identities[IdentityKind.PHONE] = list(raw["phones"])
    if raw.get("emails"):
        contact.identities[IdentityKind.EMAIL] = list(raw["emails"])
    return contact
