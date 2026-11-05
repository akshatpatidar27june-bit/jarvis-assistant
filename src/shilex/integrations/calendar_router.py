"""Which calendar the calendar tools use: Google when signed in, else the Mac Calendar.

Without either (Windows without Google sign-in) the calendar tools are hidden and
calendar_add_in_browser is offered instead (tools/features.py).
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from datetime import datetime
from typing import Any, Protocol

from shilex.integrations.google.auth import SCOPE_CALENDAR, GoogleSession
from shilex.integrations.google.calendar import (
    CalendarClient,
    CalendarError,
    CalendarEvent,
    CalendarSource,
)

NO_CALENDAR = "No calendar is connected."


class LocalCalendar(CalendarSource, Protocol):
    name: str

    def granted(self) -> bool: ...


class CalendarRouter:
    def __init__(
        self,
        google: CalendarSource,
        google_ready: Callable[[], bool],
        local: LocalCalendar | None = None,
    ) -> None:
        self._google = google
        self._google_ready = google_ready
        self._local = local

    @property
    def name(self) -> str:
        if self._google_ready():
            return "Google Calendar"
        return self._local.name if self._local is not None else ""

    def has_source(self) -> bool:
        """Some calendar can be used (the Mac one may still ask for permission)."""
        return self._google_ready() or self._local is not None

    def available(self) -> bool:
        """Usable without asking anything (for the dashboard)."""
        return self._google_ready() or (self._local is not None and self._local.granted())

    def _pick(self) -> CalendarSource:
        if self._google_ready():
            return self._google
        if self._local is not None:
            return self._local
        raise CalendarError("no_calendar", user_message=NO_CALENDAR)

    async def list_events(
        self, start: datetime, end: datetime, query: str = "", limit: int = 25
    ) -> list[CalendarEvent]:
        return await self._pick().list_events(start, end, query, limit)

    async def get(self, event_id: str) -> CalendarEvent:
        return await self._pick().get(event_id)

    async def create(self, body: dict[str, Any], notify: bool) -> CalendarEvent:
        return await self._pick().create(body, notify)

    async def patch(self, event_id: str, body: dict[str, Any], notify: bool) -> CalendarEvent:
        return await self._pick().patch(event_id, body, notify)

    async def delete(self, event_id: str, notify: bool) -> None:
        await self._pick().delete(event_id, notify)


def calendar_router(auth: GoogleSession) -> CalendarRouter:
    local: LocalCalendar | None = None
    if sys.platform == "darwin":
        from shilex.platform.macos.calendar_source import MacCalendar

        local = MacCalendar()
    return CalendarRouter(
        CalendarClient(auth), lambda: SCOPE_CALENDAR in auth.granted_scopes(), local
    )
