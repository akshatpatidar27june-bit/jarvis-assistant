"""The Mac Calendar app (EventKit), used when Google Calendar isn't signed in.

It shows every calendar added to the Mac (iCloud, Google, Exchange...), so a
Google Calendar added in System Settings → Internet Accounts works without the
app's own Google sign-in. Writes go to the default calendar for new events and
still need the user's approval (calendar tools). First use asks for macOS
calendar permission. Guests can't be invited this way.
"""

from __future__ import annotations

import asyncio
import threading
from datetime import date, datetime, time, timedelta
from typing import Any

from shilex.integrations.google.calendar import CalendarError, CalendarEvent

PERMISSION_WAIT_S = 60.0
_FREQ = {"DAILY": 0, "WEEKLY": 1, "MONTHLY": 2, "YEARLY": 3}  # EKRecurrenceFrequency
_THIS_EVENT, _FUTURE_EVENTS = 0, 1  # EKSpan
NO_ACCESS = (
    "JARVIS isn't allowed to use the Mac Calendar. Allow it in System Settings → "
    "Privacy & Security → Calendars, or sign in to Google in Connections."
)
NO_GUESTS = (
    "The Mac Calendar can't send invitations. Add the event without guests, or connect "
    "Google Calendar in Connections to invite people."
)


def _nsdate(value: datetime) -> Any:
    from Foundation import NSDate

    return NSDate.dateWithTimeIntervalSince1970_(value.timestamp())


def _local(nsdate: Any) -> datetime:
    return datetime.fromtimestamp(nsdate.timeIntervalSince1970()).astimezone()


def to_event(ev: Any) -> CalendarEvent:
    start, end, all_day = _local(ev.startDate()), _local(ev.endDate()), bool(ev.isAllDay())
    return CalendarEvent(
        id=str(ev.eventIdentifier()),
        title=str(ev.title() or "(no title)"),
        # All-day: Mac ends on the last day; Google style ends the day after.
        start=start.date() if all_day else start,
        end=end.date() + timedelta(days=1) if all_day else end,
        all_day=all_day,
        location=str(ev.location() or ""),
        description=str(ev.notes() or "")[:2000],
    )


def times_of(body: dict[str, Any]) -> tuple[datetime, datetime, bool]:
    """Start, end and all-day from a Google-style event body (start/end dateTime or date)."""
    start, end = body["start"], body["end"]
    if "date" in start:
        first = date.fromisoformat(start["date"])
        last = date.fromisoformat(end["date"]) - timedelta(days=1)  # Google's end is exclusive
        zone = datetime.now().astimezone().tzinfo
        begin = datetime.combine(first, time.min, zone)
        return begin, datetime.combine(max(last, first), time.min, zone), True
    return datetime.fromisoformat(start["dateTime"]), datetime.fromisoformat(end["dateTime"]), False


class MacCalendar:
    name = "Mac Calendar"

    def __init__(self) -> None:
        self._store: Any = None
        self._lock = threading.Lock()

    def granted(self) -> bool:
        """Allowed already (never asks; safe for background checks)."""
        import EventKit as E

        status = E.EKEventStore.authorizationStatusForEntityType_(E.EKEntityTypeEvent)
        return bool(status == getattr(E, "EKAuthorizationStatusFullAccess", 3))

    def _ready(self) -> Any:
        import EventKit as E

        with self._lock:
            if self._store is None:
                self._store = E.EKEventStore.alloc().init()
            if self.granted():
                return self._store
            done, result = threading.Event(), {"ok": False}

            def answer(granted: bool, error: object) -> None:
                result["ok"] = bool(granted)
                done.set()

            self._store.requestFullAccessToEventsWithCompletion_(answer)
            done.wait(PERMISSION_WAIT_S)
            if not result["ok"]:
                raise CalendarError("mac_calendar_denied", user_message=NO_ACCESS)
            self._store = E.EKEventStore.alloc().init()  # a fresh store sees the calendars
            return self._store

    def _find(self, store: Any, event_id: str) -> Any:
        ev = store.eventWithIdentifier_(event_id)
        if ev is None:
            raise CalendarError("404", user_message="That event wasn't found.")
        return ev

    async def list_events(
        self, start: datetime, end: datetime, query: str = "", limit: int = 25
    ) -> list[CalendarEvent]:
        def run() -> list[CalendarEvent]:
            store = self._ready()
            found = store.eventsMatchingPredicate_(
                store.predicateForEventsWithStartDate_endDate_calendars_(
                    _nsdate(start), _nsdate(end), None
                )
            )
            events = sorted((to_event(e) for e in found or []), key=lambda e: _sort_key(e.start))
            wanted = query.lower().strip()
            return [e for e in events if wanted in e.title.lower()][:limit]

        return await asyncio.to_thread(run)

    async def get(self, event_id: str) -> CalendarEvent:
        return await asyncio.to_thread(lambda: to_event(self._find(self._ready(), event_id)))

    async def create(self, body: dict[str, Any], notify: bool) -> CalendarEvent:
        def run() -> CalendarEvent:
            import EventKit as E

            store = self._ready()
            calendar = store.defaultCalendarForNewEvents()
            if calendar is None:
                raise CalendarError("no_calendar", user_message="The Mac has no calendar yet.")
            ev = E.EKEvent.eventWithEventStore_(store)
            ev.setCalendar_(calendar)
            return self._save(store, ev, body, _THIS_EVENT)

        return await asyncio.to_thread(run)

    async def patch(self, event_id: str, body: dict[str, Any], notify: bool) -> CalendarEvent:
        def run() -> CalendarEvent:
            store = self._ready()
            span = _FUTURE_EVENTS if "recurrence" in body else _THIS_EVENT
            return self._save(store, self._find(store, event_id), body, span)

        return await asyncio.to_thread(run)

    async def delete(self, event_id: str, notify: bool) -> None:
        def run() -> None:
            store = self._ready()
            ok, _error = store.removeEvent_span_commit_error_(
                self._find(store, event_id), _THIS_EVENT, True, None
            )
            if not ok:
                raise CalendarError("mac_delete", user_message="The Mac Calendar didn't delete it.")

        await asyncio.to_thread(run)

    def _save(self, store: Any, ev: Any, body: dict[str, Any], span: int) -> CalendarEvent:
        import EventKit as E

        if body.get("attendees"):
            raise CalendarError("mac_guests", user_message=NO_GUESTS)
        if "summary" in body:
            ev.setTitle_(body["summary"])
        if "start" in body and "end" in body:
            start, end, all_day = times_of(body)
            ev.setAllDay_(all_day)
            ev.setStartDate_(_nsdate(start))
            ev.setEndDate_(_nsdate(end))
        if "location" in body:
            ev.setLocation_(body["location"])
        if "description" in body:
            ev.setNotes_(body["description"])
        overrides = (body.get("reminders") or {}).get("overrides") or []
        if overrides:
            ev.setAlarms_([E.EKAlarm.alarmWithRelativeOffset_(-60.0 * overrides[0]["minutes"])])
        if "recurrence" in body:
            rules = [
                E.EKRecurrenceRule.alloc().initRecurrenceWithFrequency_interval_end_(
                    _FREQ[rule.split("FREQ=")[1]], 1, None
                )
                for rule in body["recurrence"]
                if rule.split("FREQ=")[-1] in _FREQ
            ]
            ev.setRecurrenceRules_(rules or None)
        ok, _error = store.saveEvent_span_commit_error_(ev, span, True, None)
        if not ok:
            raise CalendarError("mac_save", user_message="The Mac Calendar didn't save it.")
        return to_event(ev)


def _sort_key(value: datetime | date) -> datetime:
    if isinstance(value, datetime):
        return value
    return datetime.combine(value, time.min).astimezone()
