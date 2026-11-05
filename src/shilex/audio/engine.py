"""Voice input controller: mic -> local VAD gate -> conversation session.

Only speech (plus a short pre-roll) is streamed to the model, which keeps
cost down and gives the confirmation engine local evidence of real speech.
In half-duplex mode the mic is ignored while the assistant is talking so the
assistant never hears (and answers) itself.
"""

from __future__ import annotations

import asyncio
import logging
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol

from shilex.ai.events import Activity, AudioLevel, ConversationActivity, UserNotice
from shilex.audio.vad import EnergyVad, VadConfig, VadEvent, frame_rms, perceptual_level
from shilex.core.events import EventBus

log = logging.getLogger(__name__)

PREROLL_MS = 300
ECHO_TAIL_S = 0.35
SILENT_MIC_CHECK_S = 2.0
_END = object()


class VoiceSink(Protocol):
    async def send_audio(self, pcm: bytes) -> None: ...
    async def end_audio_stream(self) -> None: ...
    def mark_user_turn_ended(self) -> None: ...


class MicSource(Protocol):
    def start(
        self, device: int | None, on_frame: Callable[[bytes], None], on_error: Callable[[str], None]
    ) -> None: ...
    def stop(self) -> None: ...


@dataclass
class SpeechEvidence:
    """Monotonic start times of locally detected speech segments (newest last)."""

    starts: deque[float] = field(default_factory=lambda: deque(maxlen=20))

    def record(self, t: float) -> None:
        self.starts.append(t)

    def spoke_after(self, t: float) -> bool:
        return any(s > t for s in self.starts)


@dataclass
class VoiceOptions:
    device: int | None = None
    half_duplex: bool = True
    listen_timeout_s: float = 45.0


class VoiceInput:
    def __init__(
        self,
        *,
        bus: EventBus,
        sink: VoiceSink,
        mic: MicSource,
        speaker_busy: Callable[[], bool],
        options: Callable[[], VoiceOptions],
        evidence: SpeechEvidence,
        on_listen_start: Callable[[], None] = lambda: None,
        keep_alive: Callable[[], bool] = lambda: False,
        vad_config: VadConfig | None = None,
    ) -> None:
        self._bus = bus
        self._sink = sink
        self._mic = mic
        self._speaker_busy = speaker_busy
        self._options = options
        self._evidence = evidence
        self._on_listen_start = on_listen_start
        self._keep_alive = keep_alive
        self._vad = EnergyVad(vad_config)
        frame_ms = self._vad.config.frame_ms
        self._preroll: deque[bytes] = deque(maxlen=max(1, PREROLL_MS // frame_ms))
        self._queue: asyncio.Queue[object] = asyncio.Queue()
        self._sender: asyncio.Task[None] | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self.listening = False
        self._streaming = False
        self._last_activity = 0.0
        self._speaker_until = 0.0
        self._frame_count = 0
        self._nonzero_seen = False
        self._listen_started = 0.0
        self.clean: Callable[[bytes], bytes] | None = None  # e.g. echo cancellation

    # -- control -------------------------------------------------------------

    def start_listening(self) -> None:
        if self.listening:
            return
        self._loop = asyncio.get_running_loop()
        opts = self._options()
        try:
            self._mic.start(opts.device, self._from_device_thread, self._from_device_error)
        except Exception as exc:
            log.exception("could not open microphone")
            self._notice("error", f"Couldn't open the microphone ({type(exc).__name__}).", "mic")
            return
        self.listening = True
        self._vad.reset()
        self._streaming = False
        self._nonzero_seen = False
        self._frame_count = 0
        self._last_activity = self._listen_started = self._loop.time()
        if self._sender is None or self._sender.done():
            self._sender = self._loop.create_task(self._send_loop(), name="voice-sender")
        self._bus.publish(ConversationActivity(activity=Activity.LISTENING_ON))
        self._on_listen_start()

    def stop_listening(self) -> None:
        if not self.listening:
            return
        self._mic.stop()
        self.listening = False
        if self._streaming:
            self._streaming = False
            self._queue.put_nowait(_END)
        self._bus.publish(ConversationActivity(activity=Activity.LISTENING_OFF))
        self._bus.publish(AudioLevel(source="mic", level=0.0))

    def reopen_mic(self, between: Callable[[], None]) -> None:
        """Close the mic, run ``between`` (e.g. re-read the devices), reopen it if it was on."""
        self._mic.stop()
        between()
        if not self.listening:
            return
        try:
            self._mic.start(self._options().device, self._from_device_thread,
                            self._from_device_error)  # fmt: skip
        except Exception as exc:
            log.exception("could not reopen the microphone")
            self._notice("error", f"Couldn't open the microphone ({type(exc).__name__}).", "mic")
            self.stop_listening()

    def toggle(self) -> bool:
        if self.listening:
            self.stop_listening()
        else:
            self.start_listening()
        return self.listening

    async def close(self) -> None:
        self.stop_listening()
        if self._sender is not None:
            self._sender.cancel()
            await asyncio.gather(self._sender, return_exceptions=True)

    # -- frames ----------------------------------------------------------------

    def _from_device_thread(self, pcm: bytes) -> None:
        loop = self._loop
        if loop is not None and not loop.is_closed():
            loop.call_soon_threadsafe(self.on_frame, pcm)

    def _from_device_error(self, message: str) -> None:
        loop = self._loop
        if loop is not None and not loop.is_closed():
            loop.call_soon_threadsafe(self._device_failed, message)

    def _device_failed(self, message: str) -> None:
        if self.listening:
            self._notice("error", message, "mic")
            self.stop_listening()

    def on_frame(self, pcm: bytes) -> None:
        """Process one 20 ms frame on the event loop."""
        if not self.listening or self._loop is None:
            return
        if self.clean is not None:
            pcm = self.clean(pcm)
        now = self._loop.time()
        rms = frame_rms(pcm)
        self._frame_count += 1
        self._check_silent_mic(now, rms)
        if self._frame_count % 3 == 0:
            self._bus.publish(AudioLevel(source="mic", level=perceptual_level(rms)))

        opts = self._options()
        if opts.half_duplex and self._speaker_busy():
            self._speaker_until = now + ECHO_TAIL_S
        if opts.half_duplex and now < self._speaker_until:
            # Ignore our own voice; end any segment that was in progress.
            if self._streaming:
                self._end_segment()
            self._vad.reset()
            self._preroll.clear()
            self._last_activity = now
            return

        event = self._vad.process(rms)
        if event is VadEvent.SPEECH_START:
            self._streaming = True
            self._last_activity = now
            self._evidence.record(now)
            self._bus.publish(ConversationActivity(activity=Activity.USER_SPEAKING))
            for frame in self._preroll:
                self._queue.put_nowait(frame)
            self._preroll.clear()
            self._queue.put_nowait(pcm)
        elif self._streaming:
            self._queue.put_nowait(pcm)
            self._last_activity = now
            if event is VadEvent.SPEECH_END:
                self._end_segment()
                self._sink.mark_user_turn_ended()
        else:
            self._preroll.append(pcm)
            if self._keep_alive():
                self._last_activity = now  # e.g. an approval is waiting for "confirm"
            elif now - self._last_activity > opts.listen_timeout_s:
                log.info("no speech for %.0fs; stopping listening", opts.listen_timeout_s)
                self.stop_listening()

    def _end_segment(self) -> None:
        self._streaming = False
        self._queue.put_nowait(_END)

    def _check_silent_mic(self, now: float, rms: float) -> None:
        if self._nonzero_seen:
            return
        if rms > 0.0:
            self._nonzero_seen = True
        elif now - self._listen_started > SILENT_MIC_CHECK_S:
            self._nonzero_seen = True  # report once
            self._notice(
                "warning",
                "The microphone is sending pure silence. Check the Microphone permission "
                "for this app in your system privacy settings.",
                "mic_silent",
            )

    async def _send_loop(self) -> None:
        while True:
            item = await self._queue.get()
            try:
                if item is _END:
                    await self._sink.end_audio_stream()
                else:
                    assert isinstance(item, bytes)
                    await self._sink.send_audio(item)
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                # Connection problems are handled by the supervisor; just drop audio.
                log.debug("dropping audio: %s", exc)

    def _notice(self, level: str, message: str, code: str) -> None:
        self._bus.publish(UserNotice(level=level, message=message, code=code))  # type: ignore[arg-type]
