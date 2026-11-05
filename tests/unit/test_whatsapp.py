import asyncio
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from shilex.core.clock import FakeClock
from shilex.integrations.base import ConnectorState
from shilex.integrations.whatsapp.connector import WhatsAppConnector
from shilex.integrations.whatsapp.router import WhatsAppRouter
from shilex.integrations.whatsapp.tools import whatsapp_tools
from shilex.integrations.whatsapp.web import SendReceipt, WhatsAppState, phone_digits
from shilex.personal.contacts import ContactBook, IdentityKind
from shilex.safety.risk import OriginKind
from shilex.storage.database import Database
from shilex.storage.repositories import MetaStore
from shilex.tools.executor import Completed, Deferred, ToolCall
from tests.fakes.tools import make_harness


class FakeDriver:
    def __init__(self, state=WhatsAppState.READY, verified=True):
        self.state = WhatsAppState.CLOSED
        self._open_state = state
        self.verified = verified
        self.sent = []
        self.unlinked = False

    async def open(self):
        self.state = self._open_state
        return self.state

    async def wait_for_login(self, timeout_s):
        self.state = WhatsAppState.READY
        return True

    async def send(self, phone, text):
        self.sent.append((phone, text))
        return SendReceipt(self.verified, "Sent ✓" if self.verified else "didn't appear")

    async def close(self):
        self.state = WhatsAppState.CLOSED

    async def unlink(self):
        self.unlinked = True


@pytest.fixture
async def env(tmp_path):
    db = Database(tmp_path / "w.db")
    db.open()
    clock = FakeClock(datetime(2026, 10, 6, 20, 0, tzinfo=ZoneInfo("Asia/Kolkata")))
    book = ContactBook(db, "usr_1", clock)
    await book.save("Rahul Patel", aliases=["Rahul bhai"], whatsapp=["+91 98765 43210"])
    await book.save("Rahul Verma", phones=["98765 00000"])
    await book.save("Priya Shah")
    yield db, book
    db.close()


def test_phone_normalisation():
    assert phone_digits("98765 43210") == "919876543210"
    assert phone_digits("+1 (415) 555-0100") == "14155550100"
    assert phone_digits("09876543210") == "919876543210"
    assert phone_digits("0044 20 7946 0958") == "442079460958"
    assert phone_digits("12") is None


async def test_send_to_alias_requires_approval_then_verifies(env):
    _, book = env
    driver = FakeDriver()
    h = make_harness(*whatsapp_tools(driver, book, lambda: "91"))
    voice = h.confirmations.mint_resolver(OriginKind.VOICE)
    out = await h.executor.execute(
        ToolCall("whatsapp_send", {"to": "Rahul bhai", "message": "15 min late"})
    )
    assert isinstance(out, Deferred) and driver.sent == []
    fields = {f.label: f.value for f in h.confirmations.pending()[0].preview.fields}
    assert fields == {"To": "Rahul Patel (+919876543210)", "Message": "15 min late"}
    assert voice.approve(out.confirmation_id).ok
    result = await asyncio.wait_for(out.outcome, 2)
    assert result.ok and driver.sent == [("919876543210", "15 min late")]


async def test_never_guesses_and_asks_for_missing_numbers(env):
    _, book = env
    driver = FakeDriver()
    h = make_harness(*whatsapp_tools(driver, book, lambda: "91"))

    async def call(to):
        return await h.executor.execute(ToolCall("whatsapp_send", {"to": to, "message": "hi"}))

    out = await call("Rahul")
    assert isinstance(out, Completed) and out.result.error_code == "ambiguous"
    out = await call("Priya")
    assert (
        out.result.error_code == "needs_clarification"
        and "no WhatsApp number" in out.result.message
    )
    out = await call("Amit")
    assert out.result.error_code == "not_found"
    out = await call("Rahul Verma")  # falls back to the phone number
    assert isinstance(out, Deferred)
    h.confirmations.cancel_all("t")
    await out.outcome
    assert driver.sent == []


async def test_unverified_send_is_reported_as_failure(env):
    _, book = env
    driver = FakeDriver(verified=False)
    h = make_harness(*whatsapp_tools(driver, book, lambda: "91"))
    desktop = h.confirmations.mint_resolver(OriginKind.DESKTOP)
    out = await h.executor.execute(
        ToolCall("whatsapp_send", {"to": "+91 98765 43210", "message": "x"})
    )
    desktop.approve(out.confirmation_id)
    result = await asyncio.wait_for(out.outcome, 2)
    assert not result.ok and result.error_code == "unverified"


class FakeDesktop(FakeDriver):
    def __init__(self, installed=True, permitted=True, error=None):
        super().__init__()
        self._installed, self._permitted, self.error, self.prompted = (
            installed,
            permitted,
            error,
            False,
        )

    def installed(self):
        return self._installed

    def permitted(self, prompt=False):
        self.prompted = self.prompted or prompt
        return self._permitted

    def usable(self):
        return self._installed and self._permitted

    async def send(self, phone, text):
        if self.error:
            raise self.error
        return await super().send(phone, text)


async def test_web_connector_link_and_unlink(env):
    db, _ = env
    meta = MetaStore(db)
    web = FakeDriver(state=WhatsAppState.NEEDS_LOGIN)
    card = WhatsAppConnector(WhatsAppRouter(web, None, lambda: card.linked), meta)
    assert card.status().state is ConnectorState.DISCONNECTED and card.status().connect_kind == "qr"
    assert (await card.connect()).ok
    assert card.status().state is ConnectorState.CONNECTED and card.linked
    await card.disconnect()
    assert web.unlinked and not card.linked


async def test_desktop_connector_needs_accessibility(env, monkeypatch):
    db, _ = env
    import shilex.integrations.whatsapp.connector as conn

    async def no_open(*a, **k):
        return None

    monkeypatch.setattr(conn.asyncio, "to_thread", no_open)
    desktop = FakeDesktop(permitted=False)
    card = WhatsAppConnector(WhatsAppRouter(FakeDriver(), desktop, lambda: False), MetaStore(db))
    status = card.status()
    assert status.state is ConnectorState.NEEDS_ATTENTION and status.connect_kind == "accessibility"
    outcome = await card.connect()
    assert not outcome.ok and "Accessibility" in outcome.detail and desktop.prompted
    desktop._permitted = True
    assert card.status().state is ConnectorState.CONNECTED


async def test_router_prefers_desktop_and_never_double_sends():
    from shilex.integrations.whatsapp.desktop_mac import WhatsAppNotSent
    from shilex.integrations.whatsapp.web import WhatsAppError

    web = FakeDriver()
    desktop = FakeDesktop()
    router = WhatsAppRouter(web, desktop, lambda: True)
    assert (await router.send("919", "hi")).verified
    assert desktop.sent == [("919", "hi")] and web.sent == []

    desktop.error = WhatsAppNotSent("composer not found")  # nothing sent -> safe to fall back
    assert (await router.send("919", "again")).verified and web.sent == [("919", "again")]

    desktop.error = WhatsAppError("after enter")  # might have been sent -> never retry
    with pytest.raises(WhatsAppError):
        await router.send("919", "third")
    assert len(web.sent) == 1

    desktop.error = WhatsAppNotSent("x")
    router_no_web = WhatsAppRouter(FakeDriver(), desktop, lambda: False)
    with pytest.raises(WhatsAppNotSent):
        await router_no_web.send("919", "x")


async def test_contact_with_two_numbers_asks_which(env):
    _, book = env
    await book.save("Kevin Patel", aliases=["KP"], phones=["+91 98765 74536", "+61 491 570 006"])
    h = make_harness(*whatsapp_tools(FakeDriver(), book, lambda: "91"))
    out = await h.executor.execute(ToolCall("whatsapp_send", {"to": "KP", "message": "hi"}))
    assert isinstance(out, Completed) and out.result.error_code == "ambiguous"
    assert set(out.result.data["candidates"]) == {
        "Kevin Patel +919876574536",
        "Kevin Patel +61491570006",
    }
    out = await h.executor.execute(
        ToolCall("whatsapp_send", {"to": "+61491570006", "message": "hi"})
    )
    assert isinstance(out, Deferred)
    h.confirmations.cancel_all("t")
    await out.outcome


class FakeExternal:
    name = "Google Contacts"

    def __init__(self, people):
        self.people = people
        self.queries = []

    def search(self, query):
        self.queries.append(query)

        def digits(n):
            return "".join(c for c in n if c.isdigit())

        return [
            p for p in self.people if any(query in digits(n) for n in p.identities.get("phone", []))
        ]

    def problem(self):
        return ""


async def test_bare_number_shows_whose_it_is(env):
    _, book = env
    h = make_harness(*whatsapp_tools(FakeDriver(), book, lambda: "91"))
    voice = h.confirmations.mint_resolver(OriginKind.VOICE)
    await book.save("Kevin Patel", phones=["+61 491 570 006"])
    out = await h.executor.execute(
        ToolCall("whatsapp_send", {"to": "+61491570006", "message": "hi"})
    )
    assert isinstance(out, Deferred)
    request = next(r for r in h.confirmations.pending() if r.id == out.confirmation_id)
    assert request.preview.title == "Send WhatsApp message to Kevin Patel"
    assert request.preview.warning is None
    assert voice.approve(out.confirmation_id).ok  # known contact: voice is fine
    h.confirmations.cancel_all("t")


async def test_unknown_number_needs_a_click_and_warns(env):
    _, book = env
    driver = FakeDriver()
    h = make_harness(*whatsapp_tools(driver, book, lambda: "91"))
    voice = h.confirmations.mint_resolver(OriginKind.VOICE)
    desktop = h.confirmations.mint_resolver(OriginKind.DESKTOP)
    out = await h.executor.execute(
        ToolCall("whatsapp_send", {"to": "98111 22333", "message": "hi papa"})
    )
    assert isinstance(out, Deferred)
    request = h.confirmations.pending()[0]
    assert "not in your contacts" in request.preview.fields[0].value
    assert request.preview.warning and "voice approval is off" in request.preview.warning
    assert OriginKind.VOICE not in request.allowed_origins
    assert not voice.approve(out.confirmation_id).ok
    assert desktop.approve(out.confirmation_id).ok
    result = await asyncio.wait_for(out.outcome, 2)
    assert result.ok and driver.sent == [("919811122333", "hi papa")]


async def test_number_found_in_google_contacts(env):
    from shilex.personal.contacts import Contact, IdentityKind

    db, _ = env
    papa = Contact("g1", "Ajay Mehta Papa")
    papa.identities = {IdentityKind.PHONE: ["+91 99887 76655"]}
    external = FakeExternal([papa])
    book = ContactBook(
        db,
        "usr_1",
        FakeClock(datetime(2026, 10, 6, tzinfo=ZoneInfo("Asia/Kolkata"))),
        external=external,
    )
    owner = await book.owner_of_number("919988776655")
    assert owner is not None and owner.name == "Ajay Mehta Papa"
    assert await book.owner_of_number("919988776600") is None


async def test_frequent_contact_is_picked_and_explained(env):
    from shilex.personal.contact_usage import ContactUsage

    db, _ = env
    clock = FakeClock(datetime(2026, 10, 8, 20, 0, tzinfo=ZoneInfo("Asia/Kolkata")))
    usage = ContactUsage(db, "usr_1", clock)
    book = ContactBook(db, "usr_1", clock, usage=usage)
    await book.save("Harshil Patel", phones=["+91 98250 11111"])
    await book.save("Harshil Shah", phones=["+91 98250 22222"])
    driver = FakeDriver()
    h = make_harness(*whatsapp_tools(driver, book, lambda: "91"))
    desktop = h.confirmations.mint_resolver(OriginKind.DESKTOP)

    out = await h.executor.execute(ToolCall("whatsapp_send", {"to": "Harshil", "message": "hi"}))
    assert isinstance(out, Completed) and out.result.error_code == "ambiguous"

    # Three confirmed sends to Harshil Patel make him the clear favourite.
    for _ in range(3):
        out = await h.executor.execute(
            ToolCall("whatsapp_send", {"to": "Harshil Patel", "message": "hi"})
        )
        assert desktop.approve(out.confirmation_id).ok
        assert (await asyncio.wait_for(out.outcome, 2)).ok

    out = await h.executor.execute(ToolCall("whatsapp_send", {"to": "Harshil", "message": "yo"}))
    assert isinstance(out, Deferred)
    request = h.confirmations.pending()[0]
    assert request.preview.title == "Send WhatsApp message to Harshil Patel"
    assert "contact most" in request.preview.summary and "1 other match" in request.preview.summary
    assert OriginKind.VOICE in request.allowed_origins  # full name and number are shown
    h.confirmations.cancel_all("t")


async def test_most_used_number_of_one_person(env):
    from shilex.personal.contact_usage import ContactUsage

    db, _ = env
    clock = FakeClock(datetime(2026, 10, 8, 20, 0, tzinfo=ZoneInfo("Asia/Kolkata")))
    usage = ContactUsage(db, "usr_1", clock)
    book = ContactBook(db, "usr_1", clock, usage=usage)
    await book.save("Didi", phones=["+91 90000 00757", "+91 90000 00111"])
    for _ in range(3):
        await usage.record(IdentityKind.PHONE, "+91 90000 00757")
    h = make_harness(*whatsapp_tools(FakeDriver(), book, lambda: "91"))
    out = await h.executor.execute(ToolCall("whatsapp_send", {"to": "Didi", "message": "hi"}))
    assert isinstance(out, Deferred)
    request = h.confirmations.pending()[0]
    assert request.preview.fields[0].value == "Didi (+919000000757)"
    assert "number you message most" in request.preview.summary
    h.confirmations.cancel_all("t")


async def test_missing_accessibility_is_reported_not_disguised_as_web():
    from shilex.integrations.whatsapp.router import NEEDS_ACCESSIBILITY
    from shilex.integrations.whatsapp.web import WhatsAppError

    web, desktop = FakeDriver(), FakeDesktop(permitted=False)
    with pytest.raises(WhatsAppError) as info:
        await WhatsAppRouter(web, desktop, lambda: False).send("919", "hi")
    assert info.value.user_message == NEEDS_ACCESSIBILITY
    assert desktop.prompted and web.sent == [] and desktop.sent == []
