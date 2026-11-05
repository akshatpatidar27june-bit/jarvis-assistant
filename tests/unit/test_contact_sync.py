import json
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import httpx
import pytest

from shilex.core.clock import FakeClock
from shilex.core.events import EventBus
from shilex.integrations.google.auth import SCOPE_CONTACTS
from shilex.integrations.google.contacts_sync import TOKEN_KEY, GoogleContactsMirror
from shilex.personal.contact_directory import add_nickname, directory
from shilex.personal.contact_usage import ContactUsage
from shilex.personal.contacts import ContactBook, IdentityKind, Match
from shilex.storage.database import Database
from shilex.storage.repositories import MetaStore

IST = ZoneInfo("Asia/Kolkata")


def person(rid, name, phone=None, email=None, nick=None, deleted=False):
    p = {"resourceName": rid, "metadata": {"deleted": deleted}}
    if not deleted:
        p["names"] = [{"displayName": name}]
        if phone:
            p["phoneNumbers"] = [{"value": phone, "canonicalForm": phone.replace(" ", "")}]
        if email:
            p["emailAddresses"] = [{"value": email}]
        if nick:
            p["nicknames"] = [{"value": nick}]
    return p


class FakePeople:
    """people/me/connections with sync tokens and paging."""

    def __init__(self, people):
        self.people = {p["resourceName"]: p for p in people}
        self.changes: list[dict] = []
        self.expired = False
        self.requests: list[dict] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        params = dict(request.url.params)
        self.requests.append(params)
        assert params["personFields"].startswith("names")
        if "syncToken" in params:
            if self.expired:
                return httpx.Response(400, json={"error": {"status": "FAILED_PRECONDITION"}})
            items, self.changes = self.changes, []
            return httpx.Response(200, json={"connections": items, "nextSyncToken": "tok2"})
        everyone = list(self.people.values())
        if params.get("pageToken") == "p2":
            return httpx.Response(200, json={"connections": everyone[1:], "nextSyncToken": "tok1"})
        return httpx.Response(200, json={"connections": everyone[:1], "nextPageToken": "p2"})


class FakeAuth:
    def __init__(self):
        self.connected = True
        self.email = "me@example.com"

    def is_connected(self):
        return self.connected

    def granted_scopes(self):
        return frozenset({SCOPE_CONTACTS}) if self.connected else frozenset()

    async def access_token(self):
        return "ya29.test"


class NoLive:
    name = "Google Contacts"

    def search(self, query):
        return []

    def problem(self):
        return ""


@pytest.fixture
async def env(tmp_path):
    db = Database(tmp_path / "c.db")
    db.open()
    clock = FakeClock(datetime(2026, 10, 8, 20, 0, tzinfo=IST))
    people = FakePeople(
        [
            person("people/1", "Harshil Patel", phone="+91 98250 11111"),
            person("people/2", "Harshil Shah", phone="+91 98250 22222"),
            person("people/3", "Ajay Mehta Papa", phone="+91 99887 76655", nick="Papa"),
        ]
    )
    auth = FakeAuth()
    mirror = GoogleContactsMirror(
        auth, db, MetaStore(db), "usr_1", clock, EventBus(), NoLive(),
        transport=httpx.MockTransport(people.handler),
    )  # fmt: skip
    usage = ContactUsage(db, "usr_1", clock)
    book = ContactBook(
        db, "usr_1", clock, external=mirror, usage=usage, on_miss=mirror.sync_on_miss
    )
    yield db, clock, people, auth, mirror, usage, book
    db.close()


async def test_full_then_incremental_sync(env):
    db, _, people, _, mirror, _, _ = env
    assert await mirror.sync() == 3
    assert {c.name for c in mirror.all()} == {"Harshil Patel", "Harshil Shah", "Ajay Mehta Papa"}
    assert [r.get("pageToken") for r in people.requests] == [None, "p2"]
    people.changes = [
        person("people/2", "", deleted=True),
        person("people/4", "Kevin Patel", phone="+61 491 570 006"),
    ]
    assert await mirror.sync() == 2
    assert people.requests[-1]["syncToken"] == "tok1"
    assert {c.name for c in mirror.all()} == {"Harshil Patel", "Ajay Mehta Papa", "Kevin Patel"}
    assert MetaStore(db).get_sync(TOKEN_KEY) == "tok2"


async def test_expired_token_falls_back_to_full_download(env):
    _, _, people, _, mirror, _, _ = env
    await mirror.sync()
    del people.people["people/3"]
    people.expired = True
    await mirror.sync()
    assert {c.name for c in mirror.all()} == {"Harshil Patel", "Harshil Shah"}


async def test_disconnect_wipes_local_copy(env):
    _, _, _, auth, mirror, _, _ = env
    await mirror.sync()
    auth.connected = False
    await mirror.wipe()
    assert mirror.all() == [] and mirror.synced_at == ""
    assert await mirror.sync() == 0


async def test_search_by_name_nickname_and_number(env):
    _, _, _, _, mirror, _, book = env
    await mirror.sync()
    assert [c.name for c in mirror.search("papa")] == ["Ajay Mehta Papa"]
    assert [c.name for c in mirror.search("+91 98250 22222")] == ["Harshil Shah"]
    owner = await book.owner_of_number("919825011111")
    assert owner is not None and owner.name == "Harshil Patel"


async def test_two_harshils_ask_until_one_is_clearly_frequent(env):
    _, clock, _, _, mirror, usage, book = env
    await mirror.sync()
    res = await book.resolve("Harshil")
    assert res.kind is Match.AMBIGUOUS
    for _ in range(3):
        await usage.record(IdentityKind.PHONE, "919825011111")
    res = await book.resolve("Harshil")
    assert res.kind is Match.FOUND and res.by_usage and res.contact.name == "Harshil Patel"
    assert "contact most" in res.usage_note("Harshil")
    # The other Harshil gets messaged too: no clear favourite any more, so ask again.
    for _ in range(2):
        await usage.record(IdentityKind.PHONE, "919825022222")
    assert (await book.resolve("Harshil")).kind is Match.AMBIGUOUS


async def test_old_habits_fade(env):
    _, clock, _, _, mirror, usage, book = env
    await mirror.sync()
    for _ in range(3):
        await usage.record(IdentityKind.PHONE, "+91 98250 11111")
    clock.advance(timedelta(days=120).total_seconds())
    assert (await book.resolve("Harshil")).kind is Match.AMBIGUOUS


async def test_unknown_name_triggers_a_quick_sync(env):
    _, _, people, _, mirror, _, book = env
    await mirror.sync()
    people.changes = [person("people/9", "Naya Dost", phone="+91 90000 12345")]
    mirror._last_attempt = -1e9  # cooldown passed
    res = await book.resolve("Naya Dost")
    assert res.kind is Match.FOUND and res.contact.name == "Naya Dost"


async def test_directory_merges_and_nickname_wins(env):
    _, _, _, _, mirror, usage, book = env
    await mirror.sync()
    google = mirror.all()
    patel = next(c for c in google if c.name == "Harshil Patel")
    assert await add_nickname(book, google, patel.id, "Harshil") is None
    rows = await directory(book, google, usage)
    names = [r["name"] for r in rows]
    assert names.count("Harshil Patel") == 1  # Google copy hidden behind the JARVIS one
    mine = next(r for r in rows if r["name"] == "Harshil Patel")
    assert mine["source"] == "own" and "Harshil" in mine["nicknames"]
    res = await book.resolve("Harshil")
    assert res.kind is Match.FOUND and not res.by_usage and res.contact.name == "Harshil Patel"
    assert [r["name"] for r in await directory(book, google, usage, "98250 2")] == ["Harshil Shah"]


def test_stored_rows_round_trip(env):
    from shilex.integrations.google.contacts_sync import _from_row

    c = _from_row("people/1", "A", json.dumps({"aliases": ["x"], "phones": ["1"], "emails": []}))
    assert (
        c.id == "google:people/1"
        and c.aliases == ["x"]
        and c.identities == {IdentityKind.PHONE: ["1"]}
    )


async def test_switching_contacts_off_deletes_the_copy(env):
    db, clock, people, auth, _, _, _ = env
    on = [True]
    mirror = GoogleContactsMirror(
        auth, db, MetaStore(db), "usr_1", clock, EventBus(), NoLive(),
        transport=httpx.MockTransport(people.handler), enabled=lambda: on[0],
    )  # fmt: skip
    await mirror.sync()
    assert mirror.search("papa")
    on[0] = False
    assert mirror.search("papa") == [] and await mirror.sync() == 0
    await mirror.wipe()  # what the background loop does when it sees the switch off
    rows = await db.fetch_all("SELECT count(*) FROM google_contacts")
    assert rows[0][0] == 0


async def test_switching_contacts_to_another_account_starts_over(env):
    db, _, people, auth, mirror, _, _ = env
    await mirror.sync()
    assert len(mirror.all()) == 3
    auth.email = "work@studio.in"  # Contacts now follow a different Google account
    people.people = {"people/7": person("people/7", "Studio Client", phone="+91 90000 77777")}
    await mirror.sync()
    assert [c.name for c in mirror.all()] == ["Studio Client"]  # nothing left from before


async def test_unknown_address_at_start_does_not_force_a_second_full_download(env):
    # Seen 2026-10-13: right after start the account's address isn't known yet, which
    # looked like an account switch and downloaded everything twice.
    db, _, people, auth, mirror, _, _ = env
    await mirror.sync()  # full download, address known
    auth.email = None  # next app start: address not loaded yet
    await mirror.sync()
    auth.email = "me@example.com"  # address arrives
    await mirror.sync()
    full = [r for r in people.requests if "syncToken" not in r and r.get("pageToken") is None]
    assert len(full) == 1 and len(mirror.all()) == 3
