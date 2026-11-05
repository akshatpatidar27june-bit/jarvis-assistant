"""Time helpers for calendar tools: parse ISO input, describe a time span."""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta, tzinfo
from zoneinfo import ZoneInfo

from shilex.tools.context import ToolContext


def local_tz(ctx: ToolContext) -> tzinfo:
    try:
        return ZoneInfo(ctx.clock.timezone_name())
    except Exception:
        tz = ctx.clock.now().tzinfo
        assert tz is not None
        return tz


def parse_when(text: str, tz: tzinfo) -> datetime | date:
    text = text.strip()
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        return date.fromisoformat(text)
    value = datetime.fromisoformat(text.replace("Z", "+00:00"))
    return value if value.tzinfo else value.replace(tzinfo=tz)


def _day(d: date) -> str:
    return f"{d.strftime('%a')} {d.day} {d.strftime('%b')}"


def _clock(t: datetime) -> str:
    return f"{t.hour % 12 or 12}:{t.minute:02d} {'AM' if t.hour < 12 else 'PM'}"


def describe(start: datetime | date, end: datetime | date) -> str:
    """Human, platform-independent description (no %-d, which Windows lacks)."""
    if not isinstance(start, datetime):
        last = end - timedelta(days=1) if not isinstance(end, datetime) else end.date()
        if last <= start:
            return f"{_day(start)} (all day)"
        return f"{_day(start)} – {_day(last)} (all day)"
    assert isinstance(end, datetime)
    if start.date() == end.date():
        return f"{_day(start)}, {_clock(start)} – {_clock(end)}"
    return f"{_day(start)}, {_clock(start)} – {_day(end)}, {_clock(end)}"
