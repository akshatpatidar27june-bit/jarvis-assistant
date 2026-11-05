from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from shilex.core.clock import FakeClock, SystemClock
from shilex.core.ids import new_id, uuid7


def test_uuid7_version_variant_and_order():
    ids = [uuid7() for _ in range(200)]
    assert all(u.version == 7 for u in ids)
    assert all((u.int >> 62) & 0b11 == 0b10 for u in ids)
    stamps = [u.int >> 80 for u in ids]
    assert stamps == sorted(stamps)
    assert len({u.hex for u in ids}) == 200


def test_new_id_prefix():
    assert new_id("task").startswith("task_")


def test_fake_clock_requires_aware_and_advances():
    with pytest.raises(ValueError):
        FakeClock(datetime(2026, 1, 1))
    clock = FakeClock(datetime(2026, 1, 1, tzinfo=ZoneInfo("Asia/Kolkata")))
    start = clock.monotonic()
    clock.advance(90)
    assert clock.now().minute == 1 and clock.monotonic() - start == 90


def test_system_clock_is_aware():
    now = SystemClock().now()
    assert now.tzinfo is not None and now.utcoffset() is not None
