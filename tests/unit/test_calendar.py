import asyncio
import json
from datetime import date
from zoneinfo import ZoneInfo

import httpx

from shilex.integrations.google.calendar import CalendarClient
from shilex.integrations.google.calendar_tools import calendar_tools, describe, parse_when
from shilex.safety.risk import OriginKind
from shilex.tools.executor import Completed, Deferred, ToolCall
from tests.fakes.gmail_api import FakeAuth
from tests.fakes.tools import make_harness

IST = ZoneInfo("Asia/Kolkata")


class FakeCalendar:
    def __init__(self):
        self.events = {
            "e1": {
                "id": "e1",
                "summary": "Standup",
                "start": {"dateTime": "2026-10-07T10:00:00+05:30"},
                "end": {"dateTime": "2026-10-07T10:30:00+05:30"},
                "attendees": [{"email": "team@x.com"}],
            },
        }
        self.calls = []

    def handler(self, req: httpx.Request) -> httpx.Response:
        self.calls.append(req)
        path = req.url.path.split("/calendars/primary")[1]
        if path == "/events" and req.method == "GET":
            return httpx.Response(200, json={"items": list(self.events.values())})
        if path == "/events" and req.method == "POST":
            body = json.loads(req.content)
            eid = f"n{len(self.events)}"
            self.events[eid] = {"id": eid, **body}
            return httpx.Response(200, json=self.events[eid])
        eid = path.rsplit("/", 1)[1]
        if eid not in self.events:
            return httpx.Response(404)
        if req.method == "GET":
            return httpx.Response(200, json=self.events[eid])
        if req.method == "PATCH":
            self.events[eid].update(json.loads(req.content))
            return httpx.Response(200, json=self.events[eid])
        if req.method == "DELETE":
            del self.events[eid]
            return httpx.Response(204)
        return httpx.Response(400)


def harness():
    fake = FakeCalendar()
    client = CalendarClient(
        FakeAuth(), httpx.AsyncClient(transport=httpx.MockTransport(fake.handler))
    )
    h = make_harness(*calendar_tools(client))
    return h, fake


def test_parse_and_describe():
    assert parse_when("2026-10-07", IST) == date(2026, 10, 7)
    t = parse_when("2026-10-07T10:00", IST)
    assert t.tzinfo is IST
    assert describe(t, parse_when("2026-10-07T11:30", IST)) == "Wed 7 Oct, 10:00 AM – 11:30 AM"
    assert describe(date(2026, 10, 7), date(2026, 10, 8)) == "Wed 7 Oct (all day)"


async def test_list_tomorrow_uses_local_midnights():
    h, fake = harness()
    out = await h.executor.execute(ToolCall("calendar_list", {"range": "tomorrow"}))
    assert isinstance(out, Completed) and out.result.ok
    assert out.result.data["events"][0]["when"] == "Wed 7 Oct, 10:00 AM – 10:30 AM"
    params = fake.calls[-1].url.params
    assert params["timeMin"] == "2026-10-07T00:00:00+05:30"
    assert params["timeMax"] == "2026-10-08T00:00:00+05:30"


async def test_reminder_create_needs_approval_and_sends_local_time():
    h, fake = harness()
    voice = h.confirmations.mint_resolver(OriginKind.VOICE)
    out = await h.executor.execute(
        ToolCall(
            "calendar_create",
            {
                "title": "Assignment",
                "start": "2026-10-07T10:00",
                "duration_minutes": 15,
                "reminder_minutes": 0,
            },
        )
    )
    assert isinstance(out, Deferred) and len(fake.events) == 1
    preview = h.confirmations.pending()[0].preview
    fields = {f.label: f.value for f in preview.fields}
    assert preview.title == "Add “Assignment”"
    assert fields["When"] == "Wed 7 Oct, 10:00 AM – 10:15 AM"
    assert voice.approve(out.confirmation_id).ok  # voice allowed for calendar writes
    assert (await asyncio.wait_for(out.outcome, 2)).ok
    created = json.loads(fake.calls[-1].content)
    assert created["start"]["dateTime"] == "2026-10-07T10:00:00+05:30"
    assert created["reminders"]["overrides"][0]["minutes"] == 0
    assert fake.calls[-1].url.params["sendUpdates"] == "none"


async def test_guests_warned_and_end_before_start_rejected():
    h, _ = harness()
    out = await h.executor.execute(
        ToolCall(
            "calendar_create",
            {"title": "Review", "start": "2026-10-08T15:00", "attendees": ["a@b.com"]},
        )
    )
    assert "emailed to 1 guest" in h.confirmations.pending()[0].preview.warning
    h.confirmations.cancel_all("t")
    await out.outcome
    out = await h.executor.execute(
        ToolCall(
            "calendar_create",
            {"title": "x", "start": "2026-10-08T15:00", "end": "2026-10-08T14:00"},
        )
    )
    assert out.result.error_code == "needs_clarification"
    out = await h.executor.execute(
        ToolCall(
            "calendar_create", {"title": "x", "start": "2026-10-08T15:00", "attendees": ["Rahul"]}
        )
    )
    assert out.result.error_code == "needs_clarification"


async def test_update_keeps_duration_and_shows_old_time():
    h, fake = harness()
    desktop = h.confirmations.mint_resolver(OriginKind.DESKTOP)
    out = await h.executor.execute(
        ToolCall("calendar_update", {"event_id": "e1", "start": "2026-10-07T11:00"})
    )
    fields = {f.label: f.value for f in h.confirmations.pending()[0].preview.fields}
    assert fields["Was"] == "Wed 7 Oct, 10:00 AM – 10:30 AM"
    assert fields["When"] == "Wed 7 Oct, 11:00 AM – 11:30 AM"
    desktop.approve(out.confirmation_id)
    assert (await asyncio.wait_for(out.outcome, 2)).ok
    assert fake.events["e1"]["start"]["dateTime"] == "2026-10-07T11:00:00+05:30"


async def test_delete_requires_click_not_voice():
    h, fake = harness()
    voice = h.confirmations.mint_resolver(OriginKind.VOICE)
    desktop = h.confirmations.mint_resolver(OriginKind.DESKTOP)
    out = await h.executor.execute(ToolCall("calendar_delete", {"event_id": "e1"}))
    assert h.confirmations.pending()[0].preview.title == "Delete “Standup”"
    assert not voice.approve(out.confirmation_id).ok
    desktop.approve(out.confirmation_id)
    assert (await asyncio.wait_for(out.outcome, 2)).ok and "e1" not in fake.events


async def test_yearly_birthday_is_an_all_day_repeating_event():
    # 2026-10-11 18:29: "har 10 October yaad rakhna" became a one-off event + a task note.
    h, fake = harness()
    voice = h.confirmations.mint_resolver(OriginKind.VOICE)
    out = await h.executor.execute(
        ToolCall(
            "calendar_create",
            {
                "title": "Brijlal Fua ka birthday",
                "start": "2027-10-10",
                "repeat": "yearly",
                "reminder_minutes": 600,
            },
        )
    )
    fields = {f.label: f.value for f in h.confirmations.pending()[0].preview.fields}
    assert fields["Repeats"] == "every year"
    assert voice.approve(out.confirmation_id).ok
    await asyncio.wait_for(out.outcome, 2)
    body = next(e for e in fake.events.values() if e.get("summary") == "Brijlal Fua ka birthday")
    assert body["recurrence"] == ["RRULE:FREQ=YEARLY"] and body["start"] == {"date": "2027-10-10"}


def test_dates_are_not_redacted_as_phone_numbers():
    from shilex.credentials.redaction import SecretRegistry, redact

    text = redact('{"start": "2027-10-10", "phone": "+91 98765 43210"}', SecretRegistry())
    assert "2027-10-10" in text and "98765" not in text


async def test_existing_event_can_be_made_yearly():
    h, fake = harness()
    voice = h.confirmations.mint_resolver(OriginKind.VOICE)
    out = await h.executor.execute(
        ToolCall("calendar_update", {"event_id": "e1", "repeat": "yearly"})
    )
    assert voice.approve(out.confirmation_id).ok
    await asyncio.wait_for(out.outcome, 2)
    assert fake.events["e1"]["recurrence"] == ["RRULE:FREQ=YEARLY"]


async def test_same_event_that_day_is_asked_about_before_adding_again():
    h, fake = harness()
    args = {"title": "  standup ", "start": "2026-10-07T15:00", "duration_minutes": 15}
    first = await h.executor.execute(ToolCall("calendar_create", args))
    assert isinstance(first, Completed) and first.result.error_code == "needs_clarification"
    assert "already on the calendar" in first.result.message and len(fake.events) == 1
    again = await h.executor.execute(ToolCall("calendar_create", args | {"add_another": True}))
    assert isinstance(again, Deferred)  # the user still approves, and the card warns
    assert "adds another" in (h.confirmations.pending()[0].preview.warning or "")


async def test_same_title_on_another_day_is_not_a_duplicate():
    h, _ = harness()
    args = {"title": "Standup", "start": "2026-10-09T10:00"}
    out = await h.executor.execute(ToolCall("calendar_create", args))
    assert isinstance(out, Deferred)
    assert h.confirmations.pending()[0].preview.warning is None
