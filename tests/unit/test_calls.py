import asyncio
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from shilex.core.clock import FakeClock
from shilex.integrations.calls.tools import call_tools
from shilex.personal.contacts import ContactBook
from shilex.safety.risk import OriginKind
from shilex.storage.database import Database
from shilex.tools.executor import Completed, Deferred, ToolCall
from tests.fakes.tools import make_harness


@pytest.fixture
async def env(tmp_path):
    db = Database(tmp_path / "c.db")
    db.open()
    clock = FakeClock(datetime(2026, 10, 12, 9, 0, tzinfo=ZoneInfo("Asia/Kolkata")))
    book = ContactBook(db, "usr_1", clock)
    await book.save("Mummy", aliases=["Mom"], phones=["+91 98765 43210"])
    await book.save("Rahul Patel", phones=["98765 11111"])
    await book.save("Rahul Verma", phones=["98765 00000"])
    await book.save("Neha", phones=["98765 22222", "98765 33333"])
    await book.save("Priya Shah")
    opened: list[str] = []

    async def open_url(url: str) -> None:
        opened.append(url)

    h = make_harness(*call_tools(open_url, book, lambda: "91"))
    yield h, opened
    db.close()


async def _call(h, who, via=None):
    args = {"who": who} | ({"via": via} if via else {})
    return await h.executor.execute(ToolCall("call_contact", args))


async def test_voice_yes_starts_a_phone_call_through_the_iphone(env):
    h, opened = env
    voice = h.confirmations.mint_resolver(OriginKind.VOICE)
    out = await _call(h, "Mom")
    assert isinstance(out, Deferred) and opened == []  # nothing happens before approval
    request = h.confirmations.pending()[0]
    assert request.preview.title == "Call Mummy"
    fields = {f.label: f.value for f in request.preview.fields}
    assert fields == {"To": "Mummy (+919876543210)", "How": "Phone call (via iPhone)"}
    assert voice.approve(out.confirmation_id).ok
    result = await asyncio.wait_for(out.outcome, 2)
    assert result.ok and opened == ["tel:+919876543210"]
    assert "don't say it did" in str(result.for_model())


async def test_facetime_video_and_audio_links(env):
    h, opened = env
    desktop = h.confirmations.mint_resolver(OriginKind.DESKTOP)
    for via in ("facetime_video", "facetime_audio"):
        out = await _call(h, "Mummy", via)
        assert desktop.approve(out.confirmation_id).ok
        await asyncio.wait_for(out.outcome, 2)
    assert opened == ["facetime:+919876543210", "facetime-audio:+919876543210"]


async def test_never_guesses_who_to_call(env):
    h, opened = env
    out = await _call(h, "Rahul")
    assert isinstance(out, Completed) and out.result.error_code == "ambiguous"
    out = await _call(h, "Neha")
    assert out.result.error_code == "ambiguous" and len(out.result.data["candidates"]) == 2
    out = await _call(h, "Priya")
    assert out.result.error_code == "needs_clarification"
    out = await _call(h, "Amit")
    assert out.result.error_code == "not_found"
    assert opened == []


async def test_declined_call_is_not_placed(env):
    h, opened = env
    desktop = h.confirmations.mint_resolver(OriginKind.DESKTOP)
    out = await _call(h, "Mummy")
    assert desktop.reject(out.confirmation_id).ok
    result = await asyncio.wait_for(out.outcome, 2)
    assert not result.ok and opened == []


async def test_unknown_number_needs_a_click(env):
    h, opened = env
    voice = h.confirmations.mint_resolver(OriginKind.VOICE)
    desktop = h.confirmations.mint_resolver(OriginKind.DESKTOP)
    out = await _call(h, "98111 22333")
    request = h.confirmations.pending()[0]
    assert "not in your contacts" in request.preview.fields[0].value
    assert request.preview.warning and "voice approval is off" in request.preview.warning
    assert not voice.approve(out.confirmation_id).ok
    assert desktop.approve(out.confirmation_id).ok
    await asyncio.wait_for(out.outcome, 2)
    assert opened == ["tel:+919811122333"]


async def test_saved_number_typed_as_digits_shows_the_name(env):
    h, _ = env
    await _call(h, "98765 43210")
    assert h.confirmations.pending()[0].preview.title == "Call Mummy"
    h.confirmations.cancel_all("t")
