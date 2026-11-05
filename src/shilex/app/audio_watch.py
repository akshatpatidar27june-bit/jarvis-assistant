"""Keeps the mic and speaker on the right device, without restarting the app.

* A device picked in Settings → Voice applies at once.
* When the system's output changes (headphones plugged in, AirPods connected,
  back to the built-in speakers), the streams reopen on the new device, and
  "ignore the mic while speaking" follows whether headphones are in use.
"""

from __future__ import annotations

import asyncio
import logging

from shilex.ai.events import AudioLevel, UserNotice
from shilex.app.core import Core
from shilex.audio.route import current_output, refresh_portaudio
from shilex.audio.vad import frame_rms, perceptual_level

log = logging.getLogger(__name__)

POLL_S = 2.0


class AudioWatcher:
    def __init__(self, core: Core) -> None:
        self._core = core
        self._chosen = self._devices()

    def _devices(self) -> tuple[str | None, str | None]:
        voice = self._core.settings.current.voice
        return voice.input_device, voice.output_device

    def start(self) -> None:
        core = self._core
        core.audio_route.resolve()
        echo = core.audio_route.echo
        if core.voice is not None:
            core.voice.clean = echo.clean  # does nothing while echo cancellation is off
        if core.speaker is not None:
            core.speaker.on_played = echo.reference
        self._start_speaker()

    def settings_changed(self) -> None:
        if self._devices() != self._chosen:
            self._chosen = self._devices()
            log.info("audio device chosen in Settings; reopening")
            self.reopen()

    def reopen(self) -> None:
        """Close every stream, re-read the devices, open them again (event-loop thread)."""
        core = self._core
        if core.speaker is None:
            return
        core.speaker.stop()

        def reread() -> None:
            try:
                refresh_portaudio()
            except Exception:
                log.exception("couldn't re-read the audio devices")
            core.audio_route.resolve()

        if core.voice is not None:
            core.voice.reopen_mic(reread)
        else:
            reread()
        self._start_speaker()

    async def run(self) -> None:
        route = self._core.audio_route
        route.output = await asyncio.to_thread(current_output)
        if route.output is not None:
            log.info("audio output: %s (headphones: %s)", route.output.name, route.headphones)
        while True:
            await asyncio.sleep(POLL_S)
            output = await asyncio.to_thread(current_output)
            if output is None or output == route.output:
                continue
            had_headphones = route.headphones
            route.output = output
            log.info("audio output changed: %s (headphones: %s)", output.name, output.headphones)
            self.reopen()
            self._announce(had_headphones)

    def _announce(self, had_headphones: bool) -> None:
        voice = self._core.settings.current.voice
        now = self._core.audio_route.headphones
        if now == had_headphones or not (voice.half_duplex and voice.headphones_auto):
            return
        message = (
            "Headphones in use: you can now interrupt me by voice."
            if now
            else "Back on speakers: I'll ignore the mic while I talk, so I don't hear myself."
        )
        self._core.bus.publish(UserNotice(level="info", message=message, code="audio_route"))

    def _start_speaker(self) -> None:
        core = self._core
        if core.speaker is None:
            return
        loop = asyncio.get_running_loop()
        counter = 0

        def on_level(pcm: bytes) -> None:  # PortAudio thread
            nonlocal counter
            counter += 1
            if counter % 3 == 0 and not loop.is_closed():
                level = perceptual_level(frame_rms(pcm))
                loop.call_soon_threadsafe(
                    core.bus.publish, AudioLevel(source="speaker", level=level)
                )

        core.speaker.on_level = on_level
        try:
            core.speaker.start(core.audio_route.output_index)
        except Exception as exc:
            log.error("speaker unavailable: %s", exc)
