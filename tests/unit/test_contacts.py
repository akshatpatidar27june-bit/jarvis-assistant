import asyncio
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
import pytest

from shilex.core.clock import FakeClock
from shilex.integrations.google.calendar import CalendarClient
from shilex.integrations.google.calendar_tools import calendar_tools
from shilex.integrations.google.gmail_tools import gmail_tools
from shilex.personal.contact_tools import contact_tools
from shilex.personal.contacts import ContactBook, IdentityKind, Match, core_name
from shilex.storage.database import Database
from shilex.tools.executor import Completed, Deferred, ToolCall
from tests.fakes.gmail_api import FakeAuth, make_client
from tests.fakes.tools import make_harness


@pytest.fixture
async def book(tmp_path):
    db = Database(tmp_path / "c.db")
    db.open()
    clock = FakeClock(datetime(2026, 10, 6, 20, 0, tzinfo=ZoneInfo("Asia/Kolkata")))
    b = ContactBook(db, "usr_1", clock)
    await b.save(
        "Rahul Patel",
        aliases=["Rahul bhai", "College Rahul"],
        emails=["Rahul.P@Example.org"],
        whatsapp=["+91 98765 43210"],
    )
    await b.save("Rahul Verma", emails=["rverma@work.com"])
    await b.save("Priya Shah", aliases=["Priya"], phones=["98765 11111"])
    yield b
    db.close()


def test_core_name_strips_honorifics():
    assert core_name("Rahul bhai") == "rahul" and core_name("Sharma ji!") == "sharma"


async def test_alias_resolution_is_exact_and_never_guesses(book):
    res = await book.resolve("Rahul bhai")
    assert res.kind is Match.FOUND and res.contact.name == "Rahul Patel"
    assert (await book.resolve("college rahul")).contact.name == "Rahul Patel"
    res = await book.resolve("Rahul")
    assert res.kind is Match.AMBIGUOUS and {c.name for c in res.candidates} == {
        "Rahul Patel",
        "Rahul Verma",
    }
    assert (await book.resolve("Verma")).contact.name == "Rahul Verma"
    assert (await book.resolve("Priyaa")).contact.name == "Priya Shah"  # fuzzy typo
    assert (await book.resolve("Amit")).kind is Match.NOT_FOUND


async def test_need_filters_by_identity_and_normalises(book):
    res = await book.resolve("Priya", need=IdentityKind.EMAIL)
    assert res.kind is Match.NOT_FOUND
    rahul = (await book.resolve("Rahul bhai")).contact
    assert rahul.first(IdentityKind.EMAIL) == "rahul.p@example.org"
    assert rahul.first(IdentityKind.WHATSAPP) == "+919876543210"
    found = await book.by_identity(IdentityKind.EMAIL, "RVERMA@work.com")
    assert found.name == "Rahul Verma"


async def test_tools_save_merges_and_delete_needs_click(book):
    h = make_harness(*contact_tools(book))
    out = await h.executor.execute(
        ToolCall("contacts_save", {"name": "Priya Shah", "emails": ["priya@brand.com"]})
    )
    assert out.result.ok and out.result.message.startswith("Updated")
    assert len(await book.all()) == 3
    priya = (await book.resolve("Priya")).contact
    assert priya.first(IdentityKind.EMAIL) == "priya@brand.com" and priya.first(IdentityKind.PHONE)
    out = await h.executor.execute(ToolCall("contacts_delete", {"contact_id": priya.id}))
    assert isinstance(out, Deferred)
    assert "voice" not in [o.value for o in h.confirmations.pending()[0].allowed_origins]
    h.confirmations.cancel_all("t")
    await out.outcome


async def test_gmail_and_calendar_resolve_names_via_contacts(book):
    client, _ = make_client([])
    h = make_harness(*gmail_tools(client, book))
    out = await h.executor.execute(
        ToolCall("gmail_send", {"to": "Rahul bhai", "subject": "Hi", "body": "late"})
    )
    assert isinstance(out, Deferred)
    assert h.confirmations.pending()[0].preview.title == "Send email to rahul.p@example.org"
    h.confirmations.cancel_all("t")
    await out.outcome
    out = await h.executor.execute(
        ToolCall("gmail_send", {"to": "Rahul", "subject": "Hi", "body": "x"})
    )
    assert isinstance(out, Completed) and out.result.error_code == "ambiguous"
    assert "Rahul Verma <rverma@work.com>" in out.result.data["candidates"]

    cal = CalendarClient(
        FakeAuth(),
        httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={}))),
    )
    h2 = make_harness(*calendar_tools(cal, book))
    out = await h2.executor.execute(
        ToolCall(
            "calendar_create",
            {"title": "Sync", "start": "2026-10-08T15:00", "attendees": ["Rahul Verma"]},
        )
    )
    assert isinstance(out, Deferred)
    fields = {f.label: f.value for f in h2.confirmations.pending()[0].preview.fields}
    assert fields["Guests"] == "rverma@work.com"
    h2.confirmations.cancel_all("t")
    await asyncio.gather(out.outcome)


async def test_spoken_honorific_still_matches(book):
    assert (await book.resolve("Patel bhai")).contact.name == "Rahul Patel"
    assert (await book.resolve("Priya didi")).contact.name == "Priya Shah"


class FakeExternal:
    name = "Fake Contacts"

    def __init__(self, people):
        self.people = people
        self.queries = []

    def search(self, name):
        self.queries.append(name)
        n = name.lower()
        return [
            p for p in self.people if n in p.name.lower() or any(n in a.lower() for a in p.aliases)
        ]


def ext(name, phone=None, nickname=None):
    from shilex.personal.contacts import Contact

    c = Contact(id=f"mac:{name}", name=name)
    if nickname:
        c.aliases.append(nickname)
    if phone:
        c.identities[IdentityKind.PHONE] = [phone]
    return c


async def test_falls_back_to_mac_contacts_after_local(book):
    external = FakeExternal(
        [
            ext("Nisha Patel", "+91 76000 00001", nickname="Didi"),
            ext("Rahul External", "+91 70000 00000"),
        ]
    )
    book.external = external
    res = await book.resolve("Didi", need=IdentityKind.PHONE)
    assert res.kind is Match.FOUND and res.contact.name == "Nisha Patel"
    assert (await book.resolve("Nisha didi")).contact.name == "Nisha Patel"  # honorific stripped
    # Local contacts still win (and still report ambiguity) before the Mac book is consulted.
    calls = len(external.queries)
    assert (await book.resolve("Rahul")).kind is Match.AMBIGUOUS
    assert len(external.queries) == calls
    assert (await book.resolve("Nobody")).kind is Match.NOT_FOUND


async def test_hindi_script_name_without_match_asks_for_english_spelling(book):
    h = make_harness(*contact_tools(book))
    out = await h.executor.execute(ToolCall("contacts_find", {"query": "दीदी"}))
    assert out.result.ok and "English spelling" in out.result.message
