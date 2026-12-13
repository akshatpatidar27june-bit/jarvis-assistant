"""Session clipboard history and persistent one-shot reminders."""

from __future__ import annotations

import asyncio
import logging
import re
import sqlite3
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import ClassVar, Literal

from pydantic import AwareDatetime, BaseModel, Field, TypeAdapter, ValidationError

from shilex.core.clock import Clock
from shilex.core.events import EventBus, EventPayload
from shilex.core.ids import new_id
from shilex.personal.app_limits import AppLimits
from shilex.personal.workspace_files import OrganizerWatch
from shilex.storage.repositories import MetaStore
from shilex.tools.builtin.clipboard import MAX_READ, looks_secret

log = logging.getLogger(__name__)
MAX_TIMERS = 25
MAX_SECONDS = 7 * 24 * 60 * 60
ClipKind = Literal["any", "link", "email"]
_EMAIL = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")
_LINK = re.compile(r"^(?:https?://|www\.)\S+$", re.IGNORECASE)
_SECRET_URL = re.compile(
    r"[?&#](?:access[_-]?token|refresh[_-]?token|token|password|code|otp|key|signature|sig)=",
    re.IGNORECASE,
)


def private_text(text: str) -> bool:
    return looks_secret(text) or bool(_SECRET_URL.search(text))


class UtilitiesChanged(EventPayload):
    event_type: ClassVar[str] = "desktop_utilities.changed"


class ReminderDue(EventPayload):
    event_type: ClassVar[str] = "desktop_utilities.reminder_due"
    label: str


class Reminder(BaseModel):
    id: str
    label: str = Field(min_length=1, max_length=160)
    due_at: AwareDatetime


_REMINDERS = TypeAdapter(list[Reminder])


@dataclass(frozen=True)
class Clip:
    text: str
    at: datetime

    def to_dict(self) -> dict[str, str]:
        return {"text": self.text, "at": self.at.isoformat()}


class DesktopUtilities:
    def __init__(
        self,
        clock: Clock,
        bus: EventBus,
        meta: MetaStore,
        history_enabled: Callable[[], bool],
        foreground: Callable[[], str] | None = None,
    ) -> None:
        self._clock = clock
        self._bus = bus
        self._meta = meta
        self._history_enabled = history_enabled
        self.app_limits = AppLimits(clock, bus, meta, foreground)
        self.organizer = OrganizerWatch(bus, meta)
        self._clips: deque[Clip] = deque(maxlen=20)
        self._reminders: list[Reminder] = []
        self.last_due = ""
        self._loop: asyncio.AbstractEventLoop | None = None
        self._wake: asyncio.TimerHandle | None = None

    def start(self) -> None:
        raw = self._meta.get_sync("desktop_reminders")
        try:
            self._reminders = _REMINDERS.validate_json(raw) if raw else []
        except ValidationError:
            log.warning("Invalid stored reminders")
        self._loop = asyncio.get_running_loop()
        self._schedule()
        self.app_limits.start()
        self.organizer.start()

    def stop(self) -> None:
        self.organizer.stop()
        self.app_limits.stop()
        if self._wake is not None:
            self._wake.cancel()
            self._wake = None
        self._loop = None

    def record(self, text: str) -> None:
        if not self._history_enabled() or not text.strip() or len(text) > MAX_READ:
            return
        if private_text(text) or (self._clips and self._clips[0].text == text):
            return
        self._clips.appendleft(Clip(text, self._clock.now()))
        self._bus.publish(UtilitiesChanged())

    def clear_history(self) -> None:
        self._clips.clear()
        self._bus.publish(UtilitiesChanged())

    def history(
        self, query: str = "", kind: ClipKind = "any", minutes_ago: int | None = None
    ) -> list[Clip]:
        needle = query.strip().casefold()
        matches = [clip for clip in self._clips if needle in clip.text.casefold()]
        if kind == "link":
            matches = [clip for clip in matches if _LINK.fullmatch(clip.text.strip())]
        if kind == "email":
            matches = [clip for clip in matches if _EMAIL.fullmatch(clip.text.strip())]
        if minutes_ago is not None:
            target = self._clock.now() - timedelta(minutes=minutes_ago)
            matches.sort(key=lambda clip: abs(clip.at - target))
        return matches

    def reminders(self) -> list[Reminder]:
        return sorted(self._reminders, key=lambda entry: entry.due_at)

    def add_reminder(self, seconds: int, label: str) -> Reminder:
        if len(self._reminders) >= MAX_TIMERS:
            raise ValueError("Cancel a reminder before adding another.")
        label = label.strip()
        if not 1 <= seconds <= MAX_SECONDS or not 1 <= len(label) <= 160:
            raise ValueError(
                "Choose a duration between one second and seven days and a short label."
            )
        item = Reminder(
            id=new_id("reminder"),
            label=label,
            due_at=self._clock.now().astimezone(UTC) + timedelta(seconds=seconds),
        )
        self._save([*self._reminders, item])
        self._schedule()
        return item

    def cancel_reminder(self, reminder_id: str) -> bool:
        pending = [item for item in self._reminders if item.id != reminder_id]
        if len(pending) == len(self._reminders):
            return False
        self._save(pending)
        self._schedule()
        return True

    def _save(self, reminders: list[Reminder]) -> None:
        self._meta.set_sync("desktop_reminders", _REMINDERS.dump_json(reminders).decode())
        self._reminders = reminders
        self._bus.publish(UtilitiesChanged())

    def _schedule(self) -> None:
        if self._wake is not None:
            self._wake.cancel()
            self._wake = None
        if self._loop is not None and self._reminders:
            delay = (min(r.due_at for r in self._reminders) - self._clock.now()).total_seconds()
            self._wake = self._loop.call_later(max(0, min(10, delay)), self._deliver)

    def _deliver(self) -> None:
        now = self._clock.now()
        due = [item for item in self.reminders() if item.due_at <= now]
        if due:
            try:
                self._save([item for item in self._reminders if item.due_at > now])
            except (OSError, sqlite3.Error):
                log.exception("Could not save completed reminders")
                if self._loop is not None:
                    self._wake = self._loop.call_later(10, self._deliver)
                return
            for item in due:
                self.last_due = item.label
                self._bus.publish(ReminderDue(label=item.label))
        self._schedule()


_DURATION = r"(?P<count>\d+)\s*(?P<unit>seconds?|secs?|minutes?|mins?|hours?|hrs?|days?|घंटे|मिनट)"
_LOCAL_REMINDER = re.compile(
    r"^(?:remind me in|(?:set |start )?(?:an? )?timer(?: for)?)\s+"
    + _DURATION
    + r"(?:\s+(?:to|for)\s+(?P<label>.+))?[.!]?$",
    re.IGNORECASE,
)
_HINGLISH = re.compile(_DURATION + r"\s+(?:baad|बाद)\s+(?P<label>.+)", re.IGNORECASE)


def parse_reminder(text: str) -> tuple[int, str] | None:
    request = text.strip()
    match = _LOCAL_REMINDER.fullmatch(request)
    if match is None:
        if not re.search(r"yaad dil|याद दिल", request, re.IGNORECASE):
            return None
        match = _HINGLISH.search(request)
    if match is None:
        return None
    unit = match["unit"].casefold()
    label = (match["label"] or "Timer finished").strip()
    multiplier = 1
    if unit.startswith(("m", "मिनट")):
        multiplier = 60
    elif unit.startswith(("h", "घंटे")):
        multiplier = 3600
    elif unit.startswith("d"):
        multiplier = 86_400
    return int(match["count"][:10]) * multiplier, label
