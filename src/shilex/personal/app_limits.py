"""Count foreground time only for apps the user selected."""

from __future__ import annotations

import asyncio
import logging
import sqlite3
from collections.abc import Callable

from pydantic import BaseModel, Field, ValidationError

from shilex.ai.events import UserNotice
from shilex.core.clock import Clock
from shilex.core.events import EventBus
from shilex.storage.repositories import MetaStore

log = logging.getLogger(__name__)
_KEY = "daily_app_limits"
_INTERVAL = 5


class Usage(BaseModel):
    limit: int = Field(ge=1, le=1440)
    seconds: float = Field(default=0, ge=0)
    notified: bool = False


class UsageDay(BaseModel):
    day: str
    apps: dict[str, Usage] = Field(default_factory=dict)


class AppLimits:
    def __init__(
        self, clock: Clock, bus: EventBus, meta: MetaStore, foreground: Callable[[], str] | None
    ) -> None:
        self._clock, self._bus, self._meta = clock, bus, meta
        self._foreground = foreground
        self._usage = UsageDay(day=clock.now().date().isoformat())
        self._task: asyncio.Task[None] | None = None
        self._previous = ""
        self._last_sample = 0.0

    @property
    def available(self) -> bool:
        return self._foreground is not None

    def start(self) -> None:
        raw = self._meta.get_sync(_KEY)
        if raw:
            try:
                self._usage = UsageDay.model_validate_json(raw)
            except ValidationError:
                log.warning("Ignoring invalid app limits")
        self._roll_day()
        if self._foreground is not None and self._usage.apps:
            self._task = asyncio.create_task(self._watch(self._foreground))

    def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            self._task = None

    def _persist(self) -> None:
        self._meta.set_sync(_KEY, self._usage.model_dump_json())

    def _roll_day(self) -> None:
        today = self._clock.now().date().isoformat()
        if self._usage.day != today:
            self._usage = UsageDay(day=today, apps={
                app: Usage(limit=usage.limit) for app, usage in self._usage.apps.items()
            })  # fmt: skip
            self._previous = ""

    def set(self, app: str, minutes: int) -> None:
        self._roll_day()
        app = app.strip().casefold()
        if not app or (app not in self._usage.apps and len(self._usage.apps) >= 20 and minutes):
            raise ValueError("Choose a valid app, or remove one of the 20 existing limits.")
        if minutes:
            previous = self._usage.apps.get(app)
            seconds = previous.seconds if previous else 0.0
            self._usage.apps[app] = Usage(limit=minutes, seconds=seconds)
        else:
            self._usage.apps.pop(app, None)
        self._persist()
        if not self._usage.apps:
            self.stop()
            self._previous = ""
        elif self._foreground is not None and self._task is None:
            self._task = asyncio.create_task(self._watch(self._foreground))

    def list(self) -> dict[str, Usage]:
        self._roll_day()
        return self._usage.apps.copy()

    def foreground(self) -> str:
        return self._foreground() if self._foreground is not None else ""

    def _sample(self, name: str) -> None:
        self._roll_day()
        now = self._clock.monotonic()
        elapsed = now - self._last_sample
        app = name.casefold()
        usage = self._usage.apps.get(app)
        if usage is not None and app == self._previous and 0 < elapsed <= _INTERVAL * 2:
            usage.seconds += elapsed
            notify = not usage.notified and usage.seconds >= usage.limit * 60
            if notify:
                usage.notified = True
            self._persist()
            if notify:
                self._bus.publish(UserNotice(
                    level="warning", code="app_limit",
                    message=f"You've reached your {usage.limit}-minute limit for {app} today.",
                ))  # fmt: skip
        self._previous, self._last_sample = app, now

    async def _watch(self, foreground: Callable[[], str]) -> None:
        while True:
            try:
                self._sample(await asyncio.to_thread(foreground))
            except (OSError, RuntimeError, sqlite3.Error):
                log.warning("Could not record foreground app time", exc_info=True)
            await asyncio.sleep(_INTERVAL)
