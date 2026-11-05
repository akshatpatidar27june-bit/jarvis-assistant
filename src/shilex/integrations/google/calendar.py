"""Minimal Google Calendar REST client (primary calendar)."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, tzinfo
from typing import Any, Protocol
from urllib.parse import quote

import httpx

from shilex.core.errors import ShilexError
from shilex.integrations.google.auth import GoogleAuthError, GoogleSession

log = logging.getLogger(__name__)

API = "https://www.googleapis.com/calendar/v3/calendars/primary"


class CalendarError(ShilexError):
    code = "calendar"


@dataclass(frozen=True)
class CalendarEvent:
    id: str
    title: str
    start: datetime | date
    end: datetime | date
    all_day: bool
    location: str = ""
    description: str = ""
    attendees: tuple[str, ...] = ()
    link: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "start": self.start.isoformat(),
            "end": self.end.isoformat(),
            "all_day": self.all_day,
            "location": self.location,
            "attendees": list(self.attendees),
        }


def _parse_time(node: dict[str, Any]) -> tuple[datetime | date, bool]:
    if "dateTime" in node:
        return datetime.fromisoformat(node["dateTime"]), False
    return date.fromisoformat(node["date"]), True


def _title_key(title: str) -> str:
    return " ".join(title.lower().split())


def _day(value: datetime | date, tz: tzinfo) -> date:
    return value.astimezone(tz).date() if isinstance(value, datetime) else value


def parse_event(item: dict[str, Any]) -> CalendarEvent:
    start, all_day = _parse_time(item.get("start") or {})
    end, _ = _parse_time(item.get("end") or {})
    return CalendarEvent(
        id=item["id"],
        title=item.get("summary", "(no title)"),
        start=start,
        end=end,
        all_day=all_day,
        location=item.get("location", ""),
        description=(item.get("description") or "")[:2000],
        attendees=tuple(a.get("email", "") for a in item.get("attendees") or []),
        link=item.get("htmlLink", ""),
    )


def event_body(
    *,
    title: str,
    start: datetime | date,
    end: datetime | date,
    timezone: str,
    description: str = "",
    location: str = "",
    attendees: tuple[str, ...] = (),
    reminder_minutes: int | None = None,
) -> dict[str, Any]:
    def when(value: datetime | date) -> dict[str, str]:
        if isinstance(value, datetime):
            return {"dateTime": value.isoformat(), "timeZone": timezone}
        return {"date": value.isoformat()}

    body: dict[str, Any] = {"summary": title, "start": when(start), "end": when(end)}
    if description:
        body["description"] = description
    if location:
        body["location"] = location
    if attendees:
        body["attendees"] = [{"email": a} for a in attendees]
    if reminder_minutes is not None:
        body["reminders"] = {
            "useDefault": False,
            "overrides": [{"method": "popup", "minutes": reminder_minutes}],
        }
    return body


class CalendarSource(Protocol):
    """Google Calendar, or the Mac Calendar app when Google isn't signed in."""

    async def list_events(
        self, start: datetime, end: datetime, query: str = "", limit: int = 25
    ) -> list[CalendarEvent]: ...
    async def get(self, event_id: str) -> CalendarEvent: ...
    async def create(self, body: dict[str, Any], notify: bool) -> CalendarEvent: ...
    async def patch(self, event_id: str, body: dict[str, Any], notify: bool) -> CalendarEvent: ...
    async def delete(self, event_id: str, notify: bool) -> None: ...


async def same_title_on_day(
    source: CalendarSource, title: str, start: datetime | date, tz: tzinfo
) -> list[CalendarEvent]:
    """Events with this title on the same day: often the same request again (a retake)."""
    day = _day(start, tz)
    begin = datetime.combine(day, time.min, tz)
    try:
        found = await source.list_events(begin, begin + timedelta(days=1), title)
    except CalendarError:
        return []  # can't check: the approval card still shows the event
    key = _title_key(title)
    return [e for e in found if _title_key(e.title) == key and _day(e.start, tz) == day]


class CalendarClient:
    def __init__(self, auth: GoogleSession, http: httpx.AsyncClient | None = None) -> None:
        self._auth = auth
        self._http = http or httpx.AsyncClient(timeout=20)

    async def list_events(
        self, start: datetime, end: datetime, query: str = "", limit: int = 25
    ) -> list[CalendarEvent]:
        params: dict[str, Any] = {
            "timeMin": start.isoformat(),
            "timeMax": end.isoformat(),
            "singleEvents": "true",
            "orderBy": "startTime",
            "maxResults": limit,
        }
        if query:
            params["q"] = query
        data = await self._request("GET", "/events", params=params)
        return [parse_event(i) for i in data.get("items") or [] if i.get("status") != "cancelled"]

    async def get(self, event_id: str) -> CalendarEvent:
        return parse_event(await self._request("GET", f"/events/{quote(event_id)}"))

    async def create(self, body: dict[str, Any], notify: bool) -> CalendarEvent:
        params = {"sendUpdates": "all" if notify else "none"}
        return parse_event(await self._request("POST", "/events", params=params, json=body))

    async def patch(self, event_id: str, body: dict[str, Any], notify: bool) -> CalendarEvent:
        params = {"sendUpdates": "all" if notify else "none"}
        data = await self._request("PATCH", f"/events/{quote(event_id)}", params=params, json=body)
        return parse_event(data)

    async def delete(self, event_id: str, notify: bool) -> None:
        params = {"sendUpdates": "all" if notify else "none"}
        await self._request("DELETE", f"/events/{quote(event_id)}", params=params)

    async def _request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        token = await self._auth.access_token()
        try:
            resp = await self._http.request(
                method, API + path, headers={"Authorization": f"Bearer {token}"}, **kwargs
            )
        except httpx.HTTPError as exc:
            raise CalendarError(
                type(exc).__name__, user_message="Couldn't reach Calendar."
            ) from exc
        if resp.status_code == 401:
            raise GoogleAuthError("401", user_message="Google access expired. Reconnect Google.")
        if resp.status_code == 403:
            raise CalendarError(
                "403", user_message="Calendar permission missing. Reconnect Google."
            )
        if resp.status_code in (404, 410):
            raise CalendarError("404", user_message="That event wasn't found.")
        if resp.status_code >= 400:
            log.warning("calendar %s %s -> %s", method, path.split("/")[1], resp.status_code)
            raise CalendarError(str(resp.status_code), user_message="Calendar returned an error.")
        return resp.json() if resp.content else {}
