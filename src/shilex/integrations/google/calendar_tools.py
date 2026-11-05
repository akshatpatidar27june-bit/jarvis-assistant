"""Calendar tools: list (read), create / update (confirm), delete (click to confirm).

Times arrive as ISO strings produced by the model after calling
get_current_datetime ("kal 10 baje" -> "2026-10-07T10:00"). Naive times are
the user's local time. Anything vague ("evening") must be clarified by the
model before calling; the tools reject what they cannot pin down.
"""

from __future__ import annotations

import re
from datetime import date, datetime, time, timedelta
from enum import StrEnum
from typing import Literal
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field

from shilex.integrations.google.calendar import (
    CalendarEvent,
    CalendarSource,
    event_body,
    same_title_on_day,
)
from shilex.integrations.google.calendar_time import describe, local_tz, parse_when
from shilex.personal.contact_tools import ambiguity_result
from shilex.personal.contacts import ContactBook, IdentityKind, Match
from shilex.safety.confirmation import ConfirmationPreview, PreviewField
from shilex.safety.risk import Permission, RiskLevel
from shilex.tools.context import ToolContext
from shilex.tools.spec import ToolResult, ToolSpec

_EMAIL_RE = re.compile(r"^[^@\s<>]+@[^@\s<>]+\.[^@\s<>]+$")
WHEN_HELP = "ISO local time like '2026-10-07T10:00', or a date '2026-10-07' for all-day."


class Range(StrEnum):
    TODAY = "today"
    TOMORROW = "tomorrow"
    WEEK = "next_7_days"
    CUSTOM = "custom"


Repeat = Literal["none", "daily", "weekly", "monthly", "yearly"]
_REPEAT_TEXT = {"daily": "every day", "weekly": "every week", "monthly": "every month",
                "yearly": "every year"}  # fmt: skip


class ListArgs(BaseModel):
    range: Range = Field(default=Range.TODAY, description="Which period to list.")
    start: str | None = Field(default=None, description=f"For custom range. {WHEN_HELP}")
    end: str | None = Field(default=None, description="For custom range (exclusive).")
    query: str = Field(default="", max_length=100, description="Optional text to search for.")


class CreateArgs(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    start: str = Field(description=WHEN_HELP)
    end: str | None = Field(default=None, description="Optional end; else duration_minutes.")
    duration_minutes: int = Field(default=60, ge=5, le=24 * 60)
    location: str = Field(default="", max_length=300)
    description: str = Field(default="", max_length=4000)
    attendees: list[str] = Field(
        default_factory=list, max_length=20, description="Emails or saved contact names."
    )
    reminder_minutes: int | None = Field(
        default=None, ge=0, le=40320, description="Popup reminder before start (0 = at start)."
    )
    repeat: Repeat = Field(
        default="none",
        description="Repeating events, e.g. birthdays: 'yearly' with an all-day date start.",
    )
    add_another: bool = Field(
        default=False,
        description="Only after the user said yes to adding another copy of an event "
        "that is already on the calendar that day.",
    )


class UpdateArgs(BaseModel):
    event_id: str = Field(min_length=1, max_length=200)
    title: str | None = Field(default=None, max_length=200)
    start: str | None = Field(default=None, description=f"New start. {WHEN_HELP}")
    end: str | None = None
    location: str | None = Field(default=None, max_length=300)
    reminder_minutes: int | None = Field(default=None, ge=0, le=40320)
    repeat: Repeat | None = Field(default=None, description="Make it repeat (or 'none' to stop).")


class EventIdArgs(BaseModel):
    event_id: str = Field(min_length=1, max_length=200)


class PreparedEvent(BaseModel):
    repeat: Repeat = "none"
    repeat_changed: bool = False  # updates: only touch recurrence when asked
    event_id: str = ""
    title: str
    start: str
    end: str
    timezone: str
    location: str = ""
    description: str = ""
    attendees: tuple[str, ...] = ()
    reminder_minutes: int | None = None
    previous: str = ""  # human description of the old time (updates)
    in_past: bool = False
    copies: int = 0  # events with the same title already on that day


class PreparedDelete(BaseModel):
    event_id: str
    title: str
    when: str
    attendees: tuple[str, ...] = ()


def _when(p: PreparedEvent) -> tuple[datetime | date, datetime | date]:
    # Stored values are offset-aware ISO datetimes or plain dates.
    utc = ZoneInfo("UTC")
    return parse_when(p.start, utc), parse_when(p.end, utc)


def calendar_tools(client: CalendarSource, contacts: ContactBook | None = None) -> list[ToolSpec]:
    async def list_events(args: ListArgs, ctx: ToolContext) -> ToolResult:
        tz, now = local_tz(ctx), ctx.clock.now()
        midnight = datetime.combine(now.date(), time.min, tzinfo=tz)
        if args.range is Range.CUSTOM:
            if not args.start:
                return ToolResult.failure("needs_clarification", "Which dates should I check?")
            first = parse_when(args.start, tz)
            start = first if isinstance(first, datetime) else datetime.combine(first, time.min, tz)
            last = parse_when(args.end, tz) if args.end else start + timedelta(days=1)
            end = last if isinstance(last, datetime) else datetime.combine(last, time.min, tz)
        else:
            offset = {Range.TODAY: (0, 1), Range.TOMORROW: (1, 2), Range.WEEK: (0, 7)}[args.range]
            start = now if args.range is Range.TODAY else midnight + timedelta(days=offset[0])
            end = midnight + timedelta(days=offset[1])
        with ctx.reporter.step("Read calendar"):
            events = await client.list_events(start, end, args.query)
            ctx.reporter.note(f"{len(events)} event(s)")
        return ToolResult.success(
            f"{len(events)} event(s).",
            events=[e.to_dict() | {"when": describe(e.start, e.end)} for e in events],
        )

    def finish(
        p: PreparedEvent, start: datetime | date, end: datetime | date
    ) -> PreparedEvent | ToolResult:
        if type(start) is not type(end) or end <= start:
            return ToolResult.failure("needs_clarification", "The end must be after the start.")
        return p

    async def prepare_create(args: CreateArgs, ctx: ToolContext) -> PreparedEvent | ToolResult:
        tz = local_tz(ctx)
        attendees: list[str] = []
        bad = []
        for raw in (a.strip() for a in args.attendees):
            if _EMAIL_RE.match(raw):
                attendees.append(raw)
                continue
            res = await contacts.resolve(raw, need=IdentityKind.EMAIL) if contacts else None
            if res is not None and res.kind is Match.AMBIGUOUS:
                return ambiguity_result(raw, res, IdentityKind.EMAIL)
            email = res.contact.first(IdentityKind.EMAIL) if res and res.contact else None
            if email:
                attendees.append(email)
            else:
                bad.append(raw)
        if bad:
            return ToolResult.failure(
                "needs_clarification", f"I need email addresses for: {', '.join(bad)}."
            )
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
        now = ctx.clock.now()
        in_past = (start < now) if isinstance(start, datetime) else start < now.date()
        p = PreparedEvent(
            title=args.title.strip(),
            start=start.isoformat(),
            end=end.isoformat(),
            timezone=ctx.clock.timezone_name(),
            location=args.location,
            description=args.description,
            attendees=tuple(attendees),
            reminder_minutes=args.reminder_minutes,
            in_past=in_past and args.repeat == "none",
            repeat=args.repeat,
        )
        checked = finish(p, start, end)
        if isinstance(checked, ToolResult):
            return checked
        same = await same_title_on_day(client, p.title, start, tz)
        if same and not args.add_another:
            times = f" ({len(same)} times)" if len(same) > 1 else ""
            return ToolResult.failure(
                "needs_clarification",
                f"“{same[0].title}” is already on the calendar: "
                f"{describe(same[0].start, same[0].end)}{times}. Ask the user whether to "
                "add another copy; only if they say yes, call again with add_another=true.",
            )
        return p.model_copy(update={"copies": len(same)})

    async def prepare_update(args: UpdateArgs, ctx: ToolContext) -> PreparedEvent | ToolResult:
        tz = local_tz(ctx)
        with ctx.reporter.step("Find event"):
            old = await client.get(args.event_id)
        start: datetime | date = old.start
        end: datetime | date = old.end
        try:
            if args.start:
                start = parse_when(args.start, tz)
                end = parse_when(args.end, tz) if args.end else start + (old.end - old.start)  # type: ignore[operator]
            elif args.end:
                end = parse_when(args.end, tz)
        except ValueError:
            return ToolResult.failure(
                "needs_clarification", f"I couldn't read that time. {WHEN_HELP}"
            )
        p = PreparedEvent(
            event_id=old.id,
            title=(args.title or old.title).strip(),
            start=start.isoformat(),
            end=end.isoformat(),
            timezone=ctx.clock.timezone_name(),
            location=old.location if args.location is None else args.location,
            attendees=old.attendees,
            reminder_minutes=args.reminder_minutes,
            previous=describe(old.start, old.end),
            repeat=args.repeat or "none",
            repeat_changed=args.repeat is not None,
        )
        return finish(p, start, end)

    async def prepare_delete(args: EventIdArgs, ctx: ToolContext) -> PreparedDelete:
        with ctx.reporter.step("Find event"):
            ev: CalendarEvent = await client.get(args.event_id)
        return PreparedDelete(
            event_id=ev.id, title=ev.title, when=describe(ev.start, ev.end), attendees=ev.attendees
        )

    def preview(p: BaseModel) -> ConfirmationPreview:
        if isinstance(p, PreparedDelete):
            return ConfirmationPreview(
                title=f"Delete “{p.title}”",
                fields=(PreviewField(label="When", value=p.when),),
                warning="Attendees will be notified of the cancellation." if p.attendees else None,
            )
        if not isinstance(p, PreparedEvent):
            return ConfirmationPreview(title="Change calendar")
        start, end = _when(p)
        fields = [
            PreviewField(label="Title", value=p.title),
            PreviewField(label="When", value=describe(start, end)),
        ]
        if p.previous:
            fields.insert(1, PreviewField(label="Was", value=p.previous))
        if p.repeat != "none":
            fields.append(PreviewField(label="Repeats", value=_REPEAT_TEXT[p.repeat]))
        if p.location:
            fields.append(PreviewField(label="Where", value=p.location))
        if p.reminder_minutes is not None:
            fields.append(PreviewField(label="Reminder", value=f"{p.reminder_minutes} min before"))
        if p.attendees:
            fields.append(PreviewField(label="Guests", value=", ".join(p.attendees)))
        warnings = []
        if p.attendees:
            warnings.append(f"Invitations/updates will be emailed to {len(p.attendees)} guest(s).")
        if p.in_past:
            warnings.append("This time is in the past.")
        if p.copies:
            warnings.append(f"Already on the calendar that day ({p.copies}); this adds another.")
        verb = "Update" if p.event_id else "Add"
        return ConfirmationPreview(
            title=f"{verb} “{p.title}”", fields=tuple(fields), warning=" ".join(warnings) or None
        )

    def body(p: PreparedEvent) -> dict[str, object]:
        start, end = _when(p)
        data = event_body(
            title=p.title,
            start=start,
            end=end,
            timezone=p.timezone,
            description=p.description,
            location=p.location,
            attendees=p.attendees,
            reminder_minutes=p.reminder_minutes,
        )
        if p.repeat != "none":
            data["recurrence"] = [f"RRULE:FREQ={p.repeat.upper()}"]
        elif p.repeat_changed:
            data["recurrence"] = []  # stop repeating
        return data

    async def create(p: PreparedEvent, ctx: ToolContext) -> ToolResult:
        with ctx.reporter.step("Add to calendar"):
            ev = await client.create(body(p), notify=bool(p.attendees))
        return ToolResult.success(
            f"Added “{ev.title}” — {describe(ev.start, ev.end)}.", event_id=ev.id
        )

    async def update(p: PreparedEvent, ctx: ToolContext) -> ToolResult:
        with ctx.reporter.step("Update event"):
            data = body(p)
            data.pop("attendees", None)
            ev = await client.patch(p.event_id, data, notify=bool(p.attendees))
        return ToolResult.success(f"Updated “{ev.title}” — {describe(ev.start, ev.end)}.")

    async def delete(p: PreparedDelete, ctx: ToolContext) -> ToolResult:
        with ctx.reporter.step("Delete event"):
            await client.delete(p.event_id, notify=bool(p.attendees))
        return ToolResult.success(f"Deleted “{p.title}”.")

    perms, tags = frozenset({Permission.NETWORK}), frozenset({"calendar"})
    return [
        ToolSpec(
            id="calendar.list",
            model_name="calendar_list",
            display_name="Check calendar",
            description="List the user's Google Calendar events for today, tomorrow, the next "
            "7 days, or a custom range. Returns event ids for updates.",
            input_model=ListArgs,
            handler=list_events,
            risk=RiskLevel.READ_ONLY,
            permissions=perms,
            tags=tags,
            timeout_s=20,
        ),
        ToolSpec(
            id="calendar.create",
            model_name="calendar_create",
            display_name="Add event",
            description="Add an event or reminder to the user's calendar. Call "
            "get_current_datetime "
            "first to resolve words like kal/parso/Monday. If the time is vague (e.g. 'evening'), "
            "ask the user before calling. Needs user approval.",
            input_model=CreateArgs,
            handler=create,
            prepare=prepare_create,
            preview=preview,
            risk=RiskLevel.EXTERNAL_COMMS,
            permissions=perms,
            tags=tags,
            timeout_s=30,
        ),
        ToolSpec(
            id="calendar.update",
            model_name="calendar_update",
            display_name="Change event",
            description="Change an existing event (find its id with calendar_list first). "
            "Needs user approval.",
            input_model=UpdateArgs,
            handler=update,
            prepare=prepare_update,
            preview=preview,
            risk=RiskLevel.EXTERNAL_COMMS,
            permissions=perms,
            tags=tags,
            timeout_s=30,
        ),
        ToolSpec(
            id="calendar.delete",
            model_name="calendar_delete",
            display_name="Delete event",
            description="Delete an event (find its id with calendar_list first). The user must "
            "click to approve.",
            input_model=EventIdArgs,
            handler=delete,
            prepare=prepare_delete,
            preview=preview,
            risk=RiskLevel.DESTRUCTIVE,
            permissions=perms,
            tags=tags,
            timeout_s=30,
        ),
    ]
