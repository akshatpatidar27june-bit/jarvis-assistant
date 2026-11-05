"""Daily briefing: parallel parts, skipped services, and the once-a-morning trigger."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx

from shilex.ai.events import ConnectionStateChanged, ConnState
from shilex.core.events import EventBus
from shilex.personal.briefing import BriefingSources, MorningBriefing, build_briefing, daily_tools

IST = ZoneInfo("Asia/Kolkata")
NOW = datetime(2026, 10, 24, 8, 30, tzinfo=IST)


def weather_http() -> httpx.AsyncClient:
    def handler(request: httpx.Request) -> httpx.Response:
        if "geocoding" in str(request.url):
            return httpx.Response(
                200, json={"results": [{"name": "Pune", "latitude": 1, "longitude": 2}]}
            )
        return httpx.Response(200, json={
            "current": {"temperature_2m": 24, "weather_code": 0},
            "daily": {"temperature_2m_max": [31], "temperature_2m_min": [19],
                      "precipitation_probability_max": [10]},
        })  # fmt: skip

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


@dataclass
class Event:
    title: str
    start: datetime | date
    all_day: bool = False


class Calendar:
    async def list_events(self, start, end, limit=10):
        assert end - start == timedelta(days=1) and start.hour == 0
        return [
            Event("Team call", NOW.replace(hour=10)),
            Event("Mummy's birthday", NOW.date(), True),
        ]


@dataclass
class Mail:
    sender: str
    subject: str


class Gmail:
    async def search(self, query, limit):
        assert "is:unread" in query and "is:important" in query
        return [Mail("Bank", "Statement ready"), Mail("Rahul", "Lunch?")]


class OtherClient:
    address = "me@studio.in"

    async def unread(self, limit):
        return 2, [Mail("Client", "Invoice")]


class OtherMail:
    def connected(self):
        return [OtherClient()]


@dataclass
class Todo:
    title: str
    due: date | None


class Todos:
    async def in_view(self, view, limit=10):
        return [Todo("Pay rent", NOW.date()), Todo("Call bank", NOW.date() - timedelta(days=1))]


def sources(enabled=lambda _f: True, **overrides) -> BriefingSources:
    base = dict(now=lambda: NOW, city=lambda: "Pune", enabled=enabled, http=weather_http(),
                calendar=Calendar(), gmail=Gmail(), mail=OtherMail(), todos=Todos())  # fmt: skip
    return BriefingSources(**(base | overrides))


async def test_briefing_has_every_part_in_one_go():
    text = await build_briefing(sources())
    assert "Saturday, 24 October 2026" in text and "Pune: 24°C now, clear" in text
    assert "10:30 Team call" in text and "all day Mummy's birthday" in text
    assert "Bank: Statement ready" in text and "me@studio.in: 2 unread" in text
    assert "Pay rent" in text and "Call bank (overdue)" in text


async def test_switched_off_disconnected_or_failing_parts_are_left_out():
    class Broken:
        async def list_events(self, *a, **k):
            raise RuntimeError("not connected")

    text = await build_briefing(
        sources(enabled=lambda f: f != "gmail", calendar=Broken(), city=lambda: "")
    )
    assert "Gmail" not in text and "Calendar" not in text and "Weather" not in text
    assert "Pay rent" in text and "me@studio.in" in text  # the rest still arrives


async def test_tools_are_read_only_weather_and_briefing():
    names = {t.model_name: t.risk.name for t in daily_tools(sources())}
    assert names == {"get_weather": "READ_ONLY", "daily_briefing": "READ_ONLY"}


def morning(hour: int, wanted: bool, tmp_path):
    bus, sent = EventBus(), []

    async def notify(text: str) -> None:
        sent.append(text)

    now = NOW.replace(hour=hour)
    MorningBriefing(bus, lambda: wanted, notify, tmp_path / "briefing.json", lambda: now)
    return bus, sent


async def connect(bus, service="ai"):
    bus.publish(ConnectionStateChanged(service=service, state=ConnState.CONNECTED))
    await asyncio.sleep(0)
    await asyncio.sleep(0)


async def test_morning_briefing_once_per_morning_only_when_switched_on(tmp_path):
    bus, sent = morning(8, True, tmp_path)
    await connect(bus)
    await connect(bus)  # reconnects later that morning: not again
    assert len(sent) == 1 and "daily_briefing" in sent[0]
    for hour, wanted, service in ((14, True, "ai"), (8, False, "ai"), (8, True, "gmail")):
        other_bus, other_sent = morning(hour, wanted, tmp_path / f"{hour}{wanted}{service}")
        await connect(other_bus, service)
        assert other_sent == []
