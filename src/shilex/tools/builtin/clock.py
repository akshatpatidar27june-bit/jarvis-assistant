"""get_current_datetime — deterministic local time, never the session-start time."""

from __future__ import annotations

from pydantic import BaseModel

from shilex.safety.risk import RiskLevel
from shilex.tools.context import ToolContext
from shilex.tools.spec import ToolResult, ToolSpec


class NoArgs(BaseModel):
    pass


async def _handler(_: NoArgs, ctx: ToolContext) -> ToolResult:
    now = ctx.clock.now()
    offset = now.strftime("%z")
    offset = f"{offset[:3]}:{offset[3:]}" if offset else "+00:00"
    return ToolResult.success(
        now.strftime("%A, %d %B %Y, %I:%M %p").replace(" 0", " "),
        iso=now.isoformat(timespec="seconds"),
        date=now.date().isoformat(),
        time_24h=now.strftime("%H:%M"),
        time_12h=now.strftime("%I:%M %p").lstrip("0"),
        weekday=now.strftime("%A"),
        timezone=ctx.clock.timezone_name(),
        utc_offset=offset,
    )


def datetime_tool() -> ToolSpec:
    return ToolSpec(
        id="system.current_datetime",
        model_name="get_current_datetime",
        display_name="Check the time",
        description=(
            "Returns the user's current local date, time, weekday and timezone. "
            "Always call this before answering anything that depends on the current "
            "date or time (today, tomorrow, 'kal', 'parso', deadlines, schedules). "
            "Never guess the time."
        ),
        input_model=NoArgs,
        handler=_handler,
        risk=RiskLevel.READ_ONLY,
        timeout_s=2,
    )
