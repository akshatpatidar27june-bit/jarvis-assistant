"""Time sources. Everything that needs "now" receives a Clock so tests can freeze it."""

from __future__ import annotations

import time
from datetime import datetime, timedelta, tzinfo
from typing import Protocol
from zoneinfo import ZoneInfo

import tzlocal


class Clock(Protocol):
    def now(self) -> datetime:
        """Current aware datetime in the user's local timezone."""
        ...

    def monotonic(self) -> float:
        """Seconds from an arbitrary origin; only for measuring intervals."""
        ...

    def timezone_name(self) -> str: ...


class SystemClock:
    """Reads the OS clock and timezone fresh on every call (never cached)."""

    def now(self) -> datetime:
        return datetime.now(self._tz())

    def monotonic(self) -> float:
        return time.monotonic()

    def timezone_name(self) -> str:
        return tzlocal.get_localzone_name() or "UTC"

    def _tz(self) -> tzinfo:
        try:
            return ZoneInfo(self.timezone_name())
        except Exception:
            local = datetime.now().astimezone().tzinfo
            assert local is not None
            return local


class FakeClock:
    """Deterministic clock for tests."""

    def __init__(self, start: datetime, tz_name: str | None = None) -> None:
        if start.tzinfo is None:
            raise ValueError("FakeClock requires an aware datetime")
        self._now = start
        self._mono = 1000.0
        self._tz_name = tz_name or str(start.tzinfo)

    def now(self) -> datetime:
        return self._now

    def monotonic(self) -> float:
        return self._mono

    def timezone_name(self) -> str:
        return self._tz_name

    def advance(self, seconds: float) -> None:
        self._now += timedelta(seconds=seconds)
        self._mono += seconds
