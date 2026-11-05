from __future__ import annotations

from typing import Any

from shilex.app.volume_hud import AnnouncingVolume
from shilex.core.events import EventBus
from shilex.platform.base import VolumeState


class FakeVolume:
    def __init__(self) -> None:
        self.state = VolumeState(level=40, muted=False)
        self.fail_get = False

    async def get(self) -> VolumeState:
        if self.fail_get:
            raise OSError("osascript failed")
        return self.state

    async def set_level(self, level: int) -> None:
        self.state = VolumeState(level=level, muted=self.state.muted)

    async def set_muted(self, muted: bool) -> None:
        self.state = VolumeState(level=self.state.level, muted=muted)


def _collect(bus: EventBus) -> list[dict[str, Any]]:
    got: list[dict[str, Any]] = []
    bus.subscribe(lambda e: got.append(e.payload.model_dump()), types={"volume.changed"})
    return got


async def test_changes_are_announced_with_the_real_new_state():
    bus, inner = EventBus(), FakeVolume()
    got = _collect(bus)
    volume = AnnouncingVolume(inner, bus)
    await volume.set_level(25)
    await volume.set_muted(True)
    assert got == [{"level": 25, "muted": False}, {"level": 25, "muted": True}]


async def test_reading_does_not_announce():
    bus = EventBus()
    got = _collect(bus)
    assert (await AnnouncingVolume(FakeVolume(), bus).get()).level == 40
    assert got == []


async def test_failed_read_back_skips_the_indicator_but_keeps_the_change():
    bus, inner = EventBus(), FakeVolume()
    got = _collect(bus)
    inner.fail_get = True
    await AnnouncingVolume(inner, bus).set_level(70)
    assert inner.state.level == 70
    assert got == []
