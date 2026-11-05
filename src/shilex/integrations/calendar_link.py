"""calendar_add_in_browser: open a new event, filled in, on Google Calendar in the browser.

For when no calendar is connected here (Windows without Google sign-in). The
user signs in to Google in their own browser and clicks Save, so the app writes
nothing and needs no Google permission.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from urllib.parse import quote, urlencode

from pydantic import BaseModel, Field

from shilex.integrations.google.calendar_time import describe, local_tz, parse_when
from shilex.integrations.google.calendar_tools import WHEN_HELP, Repeat
from shilex.safety.risk import Permission, RiskLevel
from shilex.tools.context import ToolContext
from shilex.tools.spec import ToolResult, ToolSpec

BASE = "https://calendar.google.com/calendar/render?"


class LinkArgs(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    start: str = Field(description=WHEN_HELP)
    end: str | None = Field(default=None, description="Optional end; else duration_minutes.")
    duration_minutes: int = Field(default=60, ge=5, le=24 * 60)
    location: str = Field(default="", max_length=300)
    description: str = Field(default="", max_length=2000)
    repeat: Repeat = "none"


def _stamp(value: datetime) -> str:
    return value.astimezone(UTC).strftime("%Y%m%dT%H%M%SZ")


def event_link(args: LinkArgs, start: datetime | object, end: datetime | object) -> str:
    if isinstance(start, datetime) and isinstance(end, datetime):
        dates = f"{_stamp(start)}/{_stamp(end)}"
    else:  # all-day: plain dates, end is the day after
        dates = f"{start:%Y%m%d}/{end:%Y%m%d}"
    query = {"action": "TEMPLATE", "text": args.title.strip(), "dates": dates}
    if args.description:
        query["details"] = args.description
    if args.location:
        query["location"] = args.location
    if args.repeat != "none":
        query["recur"] = f"RRULE:FREQ={args.repeat.upper()}"
    return BASE + urlencode(query, quote_via=quote)


def calendar_link_tools(open_url: Callable[[str], Awaitable[None]]) -> list[ToolSpec]:
    async def add(args: LinkArgs, ctx: ToolContext) -> ToolResult:
        tz = local_tz(ctx)
        try:
            start = parse_when(args.start, tz)
            if args.end:
                end = parse_when(args.end, tz)
            elif isinstance(start, datetime):
                end = start + timedelta(minutes=args.duration_minutes)
            else:
                end = start + timedelta(days=1)
        except ValueError:
            return ToolResult.failure(
                "needs_clarification", f"I couldn't read that time. {WHEN_HELP}"
            )
        if type(start) is not type(end) or end <= start:
            return ToolResult.failure("needs_clarification", "The end must be after the start.")
        with ctx.reporter.step("Open Google Calendar"):
            await open_url(event_link(args, start, end))
        return ToolResult.success(
            f"Opened “{args.title.strip()}” ({describe(start, end)}) on Google Calendar in the "
            "browser. NOT saved yet: the user checks it and clicks Save there."
        )

    return [
        ToolSpec(
            id="calendar_link.add",
            model_name="calendar_add_in_browser",
            display_name="Add event in browser",
            description="Open a new event (title, time, place) filled in on Google Calendar "
            "in the browser, for the user to save. Call get_current_datetime first to resolve "
            "words like kal/Monday; ask if the time is vague.",
            input_model=LinkArgs,
            handler=add,
            risk=RiskLevel.LOCAL_CHANGE,
            permissions=frozenset({Permission.NETWORK}),
            timeout_s=20,
        )
    ]
