"""Daily briefing: date, weather, today's calendar, unread mail and tasks in one go.

Everything is fetched at the same time, each part with its own short time limit,
so one slow or disconnected service never holds up the rest. Parts the user has
switched off (Settings → Connections) or never connected are simply left out.
Read-only: nothing is marked read or changed.

``MorningBriefing`` optionally gives it unasked: the first time the user talks to
JARVIS on a morning (Settings → General → Morning briefing, off by default).
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
from pydantic import BaseModel

from shilex.ai.events import ConnectionStateChanged, ConnState
from shilex.ai.instructions import NOTICE_PREFIX
from shilex.core.events import Event, EventBus
from shilex.safety.risk import RiskLevel
from shilex.tools.builtin.weather import WeatherProblem, fetch_weather, weather_tool
from shilex.tools.context import ToolContext
from shilex.tools.spec import ToolResult, ToolSpec

log = logging.getLogger(__name__)

PART_TIMEOUT_S = 12
MAIL_LINES = 3


@dataclass
class BriefingSources:
    now: Callable[[], datetime]
    city: Callable[[], str]
    enabled: Callable[[str], bool]  # feature switch: "calendar", "gmail", "mail"
    http: httpx.AsyncClient
    calendar: Any = None  # CalendarClient
    gmail: Any = None  # GmailClient
    mail: Any = None  # MailAccounts
    todos: Any = None  # TodoList


def _clip(text: str, size: int = 70) -> str:
    text = " ".join(text.split())
    return text if len(text) <= size else text[: size - 1] + "…"


async def _weather(src: BriefingSources) -> str:
    city = src.city().strip()
    if not city:
        return ""
    try:
        return "Weather: " + await fetch_weather(src.http, city)
    except WeatherProblem:
        return ""


async def _calendar(src: BriefingSources) -> str:
    if src.calendar is None or not src.enabled("calendar"):
        return ""
    now = src.now()
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    events = await src.calendar.list_events(start, start + timedelta(days=1), limit=10)
    if not events:
        return "Calendar: nothing scheduled today."
    parts = []
    for event in events:
        timed = isinstance(event.start, datetime) and not event.all_day
        when = event.start.astimezone(now.tzinfo).strftime("%H:%M") if timed else "all day"
        parts.append(f"{when} {_clip(event.title, 50)}")
    return f"Calendar today ({len(events)}): " + "; ".join(parts) + "."


async def _gmail(src: BriefingSources) -> str:
    if src.gmail is None or not src.enabled("gmail") or not getattr(src.gmail, "can_read", True):
        return ""  # a send-only Gmail connection can't list mail
    found = await src.gmail.search("is:unread is:important newer_than:2d", MAIL_LINES)
    if not found:
        return "Gmail: no new important unread mail."
    lines = [f"{_clip(m.sender, 30)}: {_clip(m.subject)}" for m in found]
    return "Gmail, important unread: " + "; ".join(lines) + "."


async def _other_mail(src: BriefingSources) -> list[str]:
    if src.mail is None or not src.enabled("mail"):
        return []
    out = []
    for client in src.mail.connected():
        count, newest = await client.unread(MAIL_LINES)
        if count:
            lines = "; ".join(f"{_clip(m.sender, 30)}: {_clip(m.subject)}" for m in newest)
            out.append(f"{client.address}: {count} unread — {lines}.")
    return out


async def _tasks(src: BriefingSources) -> str:
    if src.todos is None:
        return ""
    from shilex.personal.todos import View

    today = src.now().date()
    due = await src.todos.in_view(View.TODAY, limit=10)
    if not due:
        return "Tasks: nothing due today."
    names = [t.title + (" (overdue)" if t.due and t.due < today else "") for t in due]
    return "Tasks due: " + "; ".join(_clip(n, 60) for n in names) + "."


async def _safe(name: str, part: Awaitable[Any]) -> Any:
    try:
        return await asyncio.wait_for(part, PART_TIMEOUT_S)
    except Exception as exc:  # one part failing never spoils the briefing
        log.info("briefing: %s skipped (%s)", name, type(exc).__name__)
        return ""


async def build_briefing(src: BriefingSources) -> str:
    now = src.now()
    weather, calendar, gmail, other, tasks = await asyncio.gather(
        _safe("weather", _weather(src)),
        _safe("calendar", _calendar(src)),
        _safe("gmail", _gmail(src)),
        _safe("mail", _other_mail(src)),
        _safe("tasks", _tasks(src)),
    )
    lines = [f"It's {now.strftime('%A, %d %B %Y, %H:%M')}.", weather, calendar, gmail]
    lines += other if isinstance(other, list) else []
    lines.append(tasks)
    return "\n".join(line for line in lines if line)


class BriefingArgs(BaseModel):
    pass


def daily_tools(src: BriefingSources) -> list[ToolSpec]:
    """get_weather and daily_briefing (both read-only)."""

    async def briefing(args: BriefingArgs, ctx: ToolContext) -> ToolResult:
        with ctx.reporter.step("Prepare briefing"):
            text = await build_briefing(src)
        return ToolResult.success(text)

    return [
        weather_tool(src.city, src.http),
        ToolSpec(
            id="personal.briefing",
            model_name="daily_briefing",
            display_name="Daily briefing",
            description="Today's date, weather, calendar, important unread email and tasks, "
            "fetched together in one call. Use for 'good morning', 'aaj ka plan kya hai', "
            "'brief me'. Summarise it in a few short spoken sentences.",
            input_model=BriefingArgs,
            handler=briefing,
            risk=RiskLevel.READ_ONLY,
            timeout_s=30,
        ),
    ]


def daily_tools_from(
    settings: Any, now: Callable[[], datetime], calendar: Any, gmail: Any, mail: Any, todos: Any
) -> list[ToolSpec]:
    """Wire the briefing to the live settings store (feature switches, the user's city)."""
    return daily_tools(
        BriefingSources(
            now=now,
            city=lambda: str(settings.current.general.city),
            enabled=lambda f: bool(getattr(settings.current.features, f, False)),
            http=httpx.AsyncClient(timeout=10),
            calendar=calendar,
            gmail=gmail,
            mail=mail,
            todos=todos,
        )
    )


class MorningBriefing:
    """Unasked briefing the first time the AI connects on a morning (if switched on)."""

    START_HOUR, END_HOUR = 4, 12

    def __init__(
        self,
        bus: EventBus,
        wanted: Callable[[], bool],
        notify: Callable[[str], Awaitable[None]],
        state_file: Path,
        now: Callable[[], datetime],
    ) -> None:
        self._wanted, self._notify, self._file, self._now = wanted, notify, state_file, now
        self._tasks: set[asyncio.Task[None]] = set()
        bus.subscribe(self._on_connection, types={ConnectionStateChanged.event_type})

    def _done_today(self, today: str) -> bool:
        try:
            return bool(json.loads(self._file.read_text()).get("date") == today)
        except (OSError, ValueError, AttributeError):
            return False

    def _on_connection(self, event: Event) -> None:
        payload = event.payload
        if not isinstance(payload, ConnectionStateChanged) or payload.service != "ai":
            return
        if payload.state is not ConnState.CONNECTED or not self._wanted():
            return
        now = self._now()
        today = now.date().isoformat()
        if not self.START_HOUR <= now.hour < self.END_HOUR or self._done_today(today):
            return
        try:
            self._file.parent.mkdir(parents=True, exist_ok=True)
            self._file.write_text(json.dumps({"date": today}))
        except OSError:
            return  # can't remember it: better no briefing than one on every connect
        notice = (
            f"{NOTICE_PREFIX} First conversation this morning and the user has the morning "
            "briefing switched on: greet them by name if you know it, call daily_briefing, "
            "and give it in a few short sentences. Don't read out whole emails."
        )
        task: asyncio.Task[None] = asyncio.get_running_loop().create_task(self._send(notice))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _send(self, notice: str) -> None:
        await self._notify(notice)
