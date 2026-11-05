"""Calendar without Google sign-in: the Mac Calendar, or a filled-in event in the browser."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo

import pytest

from shilex.config.schema import FeatureSettings
from shilex.integrations.calendar_link import calendar_link_tools
from shilex.integrations.calendar_router import CalendarRouter
from shilex.integrations.google.calendar import CalendarError, CalendarEvent
from shilex.platform.macos.calendar_source import times_of
from shilex.tools.executor import Completed, ToolCall
from shilex.tools.features import disabled_features
from tests.fakes.tools import make_harness

IST = ZoneInfo("Asia/Kolkata")


class FakeSource:
    name = "Mac Calendar"

    def __init__(self, label, allowed=True):
        self.label, self.allowed, self.created = label, allowed, []

    def granted(self):
        return self.allowed

    async def list_events(self, start, end, query="", limit=25):
        return [CalendarEvent(self.label, self.label, start, end, False)]

    async def create(self, body, notify):
        self.created.append(body)
        return CalendarEvent("n1", body["summary"], datetime.now(IST), datetime.now(IST), False)


async def test_google_when_signed_in_else_the_mac_calendar():
    google, mac = FakeSource("google"), FakeSource("mac")
    signed_in = [True]
    router = CalendarRouter(google, lambda: signed_in[0], mac)  # type: ignore[arg-type]
    now = datetime.now(IST)
    assert (await router.list_events(now, now))[0].id == "google"
    assert router.name == "Google Calendar"
    signed_in[0] = False
    assert (await router.list_events(now, now))[0].id == "mac"
    assert router.name == "Mac Calendar" and router.has_source() and router.available()


async def test_no_calendar_at_all_fails_and_hides_the_tools():
    router = CalendarRouter(FakeSource("g"), lambda: False, None)  # type: ignore[arg-type]
    assert not router.has_source() and not router.available()
    with pytest.raises(CalendarError):
        await router.list_events(datetime.now(IST), datetime.now(IST))
    off = disabled_features(FeatureSettings(), "brave", calendar=router.has_source())
    assert "calendar_api" in off and "calendar_link" not in off


def test_mac_permission_not_granted_yet_keeps_the_dashboard_quiet():
    router = CalendarRouter(FakeSource("g"), lambda: False, FakeSource("m", allowed=False))  # type: ignore[arg-type]
    assert router.has_source() and not router.available()  # never prompts from the background


def test_google_style_times_become_mac_times():
    timed = {
        "start": {"dateTime": "2026-10-31T10:00:00+05:30"},
        "end": {"dateTime": "2026-10-31T11:00:00+05:30"},
    }
    start, end, all_day = times_of(timed)
    assert not all_day and end - start == timedelta(hours=1)
    whole_day = {"start": {"date": "2026-10-31"}, "end": {"date": "2026-11-01"}}
    start, end, all_day = times_of(whole_day)
    assert all_day and start.date() == end.date() == date(2026, 10, 31)


async def test_add_in_browser_opens_a_filled_in_google_calendar_event():
    opened: list[str] = []

    async def open_url(url: str) -> None:
        opened.append(url)

    h = make_harness(*calendar_link_tools(open_url))
    args = {"title": "Dentist", "start": "2026-11-02T10:00", "duration_minutes": 30}
    out = await h.executor.execute(ToolCall("calendar_add_in_browser", args))
    assert isinstance(out, Completed) and out.result.ok  # opens at once: the user saves it
    assert "NOT saved" in out.result.message
    query = parse_qs(urlsplit(opened[0]).query)
    assert query["action"] == ["TEMPLATE"] and query["text"] == ["Dentist"]
    assert query["dates"] == ["20261102T043000Z/20261102T050000Z"]  # 10:00 IST in UTC

    yearly = {"title": "Maa ka birthday", "start": "2026-12-05", "repeat": "yearly"}
    await h.executor.execute(ToolCall("calendar_add_in_browser", yearly))
    query = parse_qs(urlsplit(opened[1]).query)
    assert query["dates"] == ["20261205/20261206"] and query["recur"] == ["RRULE:FREQ=YEARLY"]
