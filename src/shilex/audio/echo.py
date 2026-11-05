"""Echo cancellation, so the user can interrupt on laptop speakers (experimental).

Without it the mic is ignored while the assistant talks (half-duplex), or the
assistant would hear itself. Here every block the speaker actually plays is
given to WebRTC's echo canceller (via the livekit package) as the reference, and
the mic frames are cleaned against it before anything else sees them. Then the
mic can stay open while the assistant speaks: the user can talk over it, and a
spoken "stop" is heard. Off by default (Settings → Voice); if the library can't
load, nothing changes.

Audio never leaves this computer for this: the canceller runs locally.
"""

from __future__ import annotations

import logging
import math
import threading
import time
from collections.abc import Callable
from typing import Any

from shilex.audio.devices import resample

log = logging.getLogger(__name__)

RATE = 16_000  # the mic's rate; the reference is resampled to it
FRAME = RATE // 100  # the canceller works on 10 ms frames
SAMPLE_BYTES = 2
DELAY_MS = 60  # a starting guess for speaker + mic latency; the canceller adapts
REPORT_S = 5.0  # how often to log how much of the assistant's voice gets through


class EchoCanceller:
    def __init__(self, enabled: Callable[[], bool]) -> None:
        self._enabled = enabled
        self._lock = threading.Lock()  # the speaker and the mic call from their own threads
        self._apm: Any = None
        self._failed = False
        self._ref = b""
        self._mic = b""
        self._stats = [0.0, 0.0, 0.0, 0]  # speaker, mic before, mic after (energy), frames
        self._report_at = time.monotonic() + REPORT_S

    @property
    def active(self) -> bool:
        """Turned on, and the canceller is available (the mic may stay open while speaking)."""
        return self._enabled() and self._load() is not None

    def _load(self) -> Any:
        if self._apm is None and not self._failed:
            try:
                from livekit import rtc

                self._apm = rtc.AudioProcessingModule(
                    echo_cancellation=True,
                    noise_suppression=True,
                    high_pass_filter=True,
                    auto_gain_control=False,
                )
                self._apm.set_stream_delay_ms(DELAY_MS)
                log.info("echo cancellation ready")
            except Exception as exc:
                self._failed = True
                log.warning("echo cancellation unavailable: %s", exc)
        return self._apm

    def reference(self, pcm: bytes, rate: int) -> None:
        """What the speaker just played (its own thread). Silence counts too."""
        if not self._enabled() or self._load() is None:
            return
        data = resample(pcm, rate, RATE) if rate != RATE else pcm
        with self._lock:
            self._ref += data
            while len(self._ref) >= FRAME * SAMPLE_BYTES:
                chunk, self._ref = (
                    self._ref[: FRAME * SAMPLE_BYTES],
                    self._ref[FRAME * SAMPLE_BYTES :],
                )
                self._apm.process_reverse_stream(_frame(chunk))
                self._stats[0] += _energy(chunk)

    def clean(self, pcm: bytes) -> bytes:
        """One mic frame (16 kHz PCM16) with the assistant's own voice removed."""
        if not self._enabled() or self._load() is None:
            return pcm
        out = bytearray()
        with self._lock:
            self._mic += pcm
            while len(self._mic) >= FRAME * SAMPLE_BYTES:
                chunk, self._mic = (
                    self._mic[: FRAME * SAMPLE_BYTES],
                    self._mic[FRAME * SAMPLE_BYTES :],
                )
                frame = _frame(chunk)
                self._apm.process_stream(frame)
                cleaned = bytes(frame.data)  # the frame is cleaned in place
                out += cleaned
                self._stats[1] += _energy(chunk)
                self._stats[2] += _energy(cleaned)
                self._stats[3] += 1
            self._report()
        # Keep the frame length the VAD expects (a remainder waits for the next frame).
        return bytes(out).ljust(len(pcm), b"\x00")[: len(pcm)]

    def _report(self) -> None:
        """While the assistant talks, log how loud its voice is in the mic, before and
        after cleaning (the residue is what could make it interrupt itself)."""
        now = time.monotonic()
        if now < self._report_at:
            return
        speaker, before, after, frames = self._stats
        self._stats = [0.0, 0.0, 0.0, 0]
        self._report_at = now + REPORT_S
        if frames and speaker / frames > 1e-6:  # only while something was played
            removed = 10 * math.log10(max(before, 1e-12) / max(after, 1e-12))
            log.info(
                "echo: speaker %.1f dB, mic %.1f dB → %.1f dB after cleaning (%.1f dB removed)",
                _db(speaker / frames), _db(before / frames), _db(after / frames), removed,
            )  # fmt: skip


def _energy(pcm: bytes) -> float:
    if not pcm:
        return 0.0
    samples = memoryview(pcm).cast("h")
    return sum(s * s for s in samples) / (len(samples) * 32768.0**2)


def _db(energy: float) -> float:
    return 10 * math.log10(max(energy, 1e-12))


def _frame(chunk: bytes) -> Any:
    from livekit import rtc

    return rtc.AudioFrame(chunk, RATE, 1, FRAME)
