"""email_compose: a filled-in email opens in Gmail / Outlook / Mail; the user sends it."""

from __future__ import annotations

from datetime import datetime
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo

import pytest

from shilex.core.clock import FakeClock
from shilex.integrations.compose import WEB_MAX, compose_tools, compose_url
from shilex.personal.contacts import ContactBook
from shilex.storage.database import Database
from shilex.tools.executor import Completed, ToolCall
from tests.fakes.tools import make_harness


@pytest.fixture
async def env(tmp_path):
    db = Database(tmp_path / "c.db")
    db.open()
    clock = FakeClock(datetime(2026, 10, 31, 9, 0, tzinfo=ZoneInfo("Asia/Kolkata")))
    book = ContactBook(db, "usr_1", clock)
    await book.save("Mummy", aliases=["Mom"], emails=["mom@example.com"])
    await book.save("Rahul Patel", emails=["rahul.p@example.com"])
    await book.save("Rahul Verma", emails=["rahul.v@example.com"])
    await book.save("Priya Shah")
    opened: list[str] = []

    async def open_url(url: str) -> None:
        opened.append(url)

    yield make_harness(*compose_tools(open_url, book)), opened
    db.close()


async def _compose(h, **args):
    out = await h.executor.execute(ToolCall("email_compose", args))
    assert isinstance(out, Completed)  # opens straight away: nothing is sent by the app
    return out.result


async def test_opens_gmail_compose_for_a_saved_contact(env):
    h, opened = env
    result = await _compose(h, to="Mom", subject="Dinner", body="Aaj 8 baje?")
    assert result.ok and "NOT sent" in result.message
    url = urlsplit(opened[0])
    assert url.netloc == "mail.google.com"
    query = parse_qs(url.query)
    assert query["to"] == ["mom@example.com"] and query["su"] == ["Dinner"]
    assert query["body"] == ["Aaj 8 baje?"] and query["view"] == ["cm"]


async def test_outlook_and_mail_app_links(env):
    h, opened = env
    await _compose(h, to="a@b.co", subject="Hi there", body="x&y", via="outlook")
    await _compose(h, to="a@b.co", subject="Hi there", body="x&y", via="mail_app")
    assert opened[0].startswith("https://outlook.office.com/mail/deeplink/compose?to=a%40b.co")
    assert opened[1] == "mailto:a@b.co?subject=Hi%20there&body=x%26y"


async def test_never_guesses_the_recipient(env):
    h, opened = env
    ambiguous = await _compose(h, to="Rahul", body="hi")
    no_email = await _compose(h, to="Priya", body="hi")
    unknown = await _compose(h, to="Zorawar", body="hi")
    assert ambiguous.error_code == "ambiguous"
    assert no_email.error_code == "not_found" and unknown.error_code == "not_found"
    assert opened == []


async def test_empty_recipient_is_left_for_the_user(env):
    h, opened = env
    result = await _compose(h, body="Draft text")
    assert result.ok and parse_qs(urlsplit(opened[0]).query)["body"] == ["Draft text"]


def test_long_text_is_cut_and_reported():
    url, cut = compose_url("", "s", "x" * (WEB_MAX + 500), "gmail")
    assert cut and len(url) < WEB_MAX + 300
