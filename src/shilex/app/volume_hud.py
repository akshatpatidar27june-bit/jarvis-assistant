"""Announce volume changes so the UI can show an on-screen indicator.

macOS shows no HUD when the volume is set by script, so the user wouldn't see
what JARVIS changed. Wrapping the platform's volume control covers every path
(voice, quick actions, routines, the phone remote).
"""

from __future__ import annotations

import logging
from typing import ClassVar

from shilex.core.events import EventBus, EventPayload
from shilex.platform.base import VolumeControl, VolumeState

log = logging.getLogger(__name__)


class VolumeShown(EventPayload):
    event_type: ClassVar[str] = "volume.changed"

    level: int
    muted: bool


class AnnouncingVolume:
    def __init__(self, inner: VolumeControl, bus: EventBus) -> None:
        self._inner = inner
        self._bus = bus

    async def get(self) -> VolumeState:
        return await self._inner.get()

    async def set_level(self, level: int) -> None:
        await self._inner.set_level(level)
        await self._announce()

    async def set_muted(self, muted: bool) -> None:
        await self._inner.set_muted(muted)
        await self._announce()

    async def _announce(self) -> None:
        try:
            state = await self._inner.get()
        except Exception:
            log.debug("volume read after change failed", exc_info=True)
            return
        self._bus.publish(VolumeShown(level=state.level, muted=state.muted))
