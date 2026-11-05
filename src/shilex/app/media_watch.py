"""Notices when music or a video starts or stops playing on this computer."""

from __future__ import annotations

import asyncio
import logging
from typing import ClassVar

from shilex.core.events import EventBus, EventPayload
from shilex.platform.base import MediaControl

log = logging.getLogger(__name__)

POLL_S = 1.5
PLAYING_AFTER_S = 4.0  # short sounds (notifications, a tab's beep) are not music
STOPPED_AFTER_POLLS = 2  # a gap between songs doesn't count as stopped


class MediaPlaybackChanged(EventPayload):
    event_type: ClassVar[str] = "media.playback"

    playing: bool


class MediaWatch:
    def __init__(self, bus: EventBus, media: MediaControl | None) -> None:
        self._bus = bus
        self._media = media
        self.playing = False
        self._sounding_since: float | None = None
        self._quiet_polls = 0

    async def run(self) -> None:
        if self._media is None:
            return
        failures = 0
        while True:
            try:
                sounding = await asyncio.to_thread(self._media.anything_playing)
                failures = 0
            except Exception:
                failures += 1
                if failures == 3:
                    log.exception("can't read playback state")
                sounding = False
            self.observe(sounding, asyncio.get_running_loop().time())
            await asyncio.sleep(POLL_S)

    def observe(self, sounding: bool, now: float) -> None:
        """One poll result; flips ``playing`` only for sustained changes."""
        if sounding:
            self._quiet_polls = 0
            if self._sounding_since is None:
                self._sounding_since = now
            start = not self.playing and now - self._sounding_since >= PLAYING_AFTER_S
            if start:
                self._set(True)
        else:
            self._sounding_since = None
            self._quiet_polls += 1
            if self.playing and self._quiet_polls >= STOPPED_AFTER_POLLS:
                self._set(False)

    def _set(self, playing: bool) -> None:
        self.playing = playing
        log.info("media %s", "playing" if playing else "stopped")
        self._bus.publish(MediaPlaybackChanged(playing=playing))
