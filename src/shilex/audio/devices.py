"""Audio device discovery and the PortAudio-backed mic/speaker streams."""

from __future__ import annotations

import logging
import threading
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass

import numpy as np

log = logging.getLogger(__name__)

# PortAudio must not list devices while it is re-reading them (see audio.route).
PORTAUDIO_LOCK = threading.Lock()


@dataclass(frozen=True)
class AudioDevice:
    index: int
    name: str
    is_input: bool
    is_output: bool
    is_default: bool


def list_devices() -> list[AudioDevice]:
    import sounddevice as sd

    with PORTAUDIO_LOCK:
        default_in, default_out = sd.default.device
        found = list(sd.query_devices())
    devices = []
    for index, info in enumerate(found):
        is_in = info["max_input_channels"] > 0
        is_out = info["max_output_channels"] > 0
        devices.append(
            AudioDevice(
                index=index,
                name=str(info["name"]),
                is_input=is_in,
                is_output=is_out,
                is_default=index in (default_in, default_out),
            )
        )
    return devices


def resolve_device(name: str | None, *, want_input: bool) -> int | None:
    """Map a saved device name to a PortAudio index; None means system default."""
    if not name:
        return None
    for dev in list_devices():
        if dev.name == name and (dev.is_input if want_input else dev.is_output):
            return dev.index
    log.warning("audio device %r not found; using default", name)
    return None


def resample(pcm: bytes, src_rate: int, dst_rate: int) -> bytes:
    """Linear-interpolation resampler for mono int16 (speech-quality is enough)."""
    if src_rate == dst_rate or not pcm:
        return pcm
    samples = np.frombuffer(pcm, dtype=np.int16).astype(np.float32)
    n_out = max(1, round(len(samples) * dst_rate / src_rate))
    positions = np.linspace(0, len(samples) - 1, n_out)
    out = np.interp(positions, np.arange(len(samples)), samples)
    return np.clip(out, -32768, 32767).astype(np.int16).tobytes()


FrameCallback = Callable[[bytes], None]


class SoundDeviceMic:
    """Captures 16 kHz mono PCM16 frames; resamples if the device can't do 16 kHz."""

    def __init__(self, rate: int = 16_000, frame_ms: int = 20) -> None:
        self.rate = rate
        self.frame_ms = frame_ms
        self._stream: object | None = None

    def start(
        self, device: int | None, on_frame: FrameCallback, on_error: Callable[[str], None]
    ) -> None:
        import sounddevice as sd

        self.stop()
        native = self.rate
        try:
            sd.check_input_settings(device=device, samplerate=self.rate, channels=1, dtype="int16")
        except Exception:
            native = int(sd.query_devices(device, "input")["default_samplerate"])
        block = int(native * self.frame_ms / 1000)

        def callback(indata: bytes, frames: int, time: object, status: object) -> None:
            if status:
                log.debug("mic status: %s", status)
            data = bytes(indata)
            on_frame(resample(data, native, self.rate) if native != self.rate else data)

        def finished() -> None:
            if self._stream is not None:
                on_error("Microphone stream stopped unexpectedly.")

        stream = sd.RawInputStream(
            samplerate=native,
            blocksize=block,
            device=device,
            channels=1,
            dtype="int16",
            callback=callback,
            finished_callback=finished,
        )
        stream.start()
        self._stream = stream

    def stop(self) -> None:
        stream, self._stream = self._stream, None
        if stream is not None:
            try:
                stream.stop()  # type: ignore[attr-defined]
                stream.close()  # type: ignore[attr-defined]
            except Exception:
                log.exception("error closing mic stream")


class SoundDeviceSpeaker:
    """Plays queued PCM16 mono audio. ``flush`` drops everything not yet played."""

    def __init__(self, rate: int = 24_000) -> None:
        self.rate = rate
        self._lock = threading.Lock()
        self._chunks: deque[bytes] = deque()
        self._partial = b""
        self._stream: object | None = None
        self.on_level: Callable[[bytes], None] | None = None
        # Every block played, silence included (the echo canceller's reference).
        self.on_played: Callable[[bytes, int], None] | None = None

    @property
    def is_playing(self) -> bool:
        with self._lock:
            return bool(self._chunks or self._partial)

    def start(self, device: int | None) -> None:
        import sounddevice as sd

        self.stop()
        stream = sd.RawOutputStream(
            samplerate=self.rate,
            blocksize=int(self.rate * 0.02),
            device=device,
            channels=1,
            dtype="int16",
            callback=self._fill,
        )
        stream.start()
        self._stream = stream

    def stop(self) -> None:
        stream, self._stream = self._stream, None
        if stream is not None:
            try:
                stream.stop()  # type: ignore[attr-defined]
                stream.close()  # type: ignore[attr-defined]
            except Exception:
                log.exception("error closing speaker stream")
        self.flush()

    def play(self, pcm: bytes, sample_rate: int) -> None:
        if sample_rate != self.rate:
            pcm = resample(pcm, sample_rate, self.rate)
        with self._lock:
            self._chunks.append(pcm)

    def flush(self) -> None:
        with self._lock:
            self._chunks.clear()
            self._partial = b""

    def _fill(self, outdata: memoryview, frames: int, time: object, status: object) -> None:
        needed = frames * 2
        out = bytearray()
        with self._lock:
            buf = self._partial
            while len(buf) < needed and self._chunks:
                buf += self._chunks.popleft()
            out += buf[:needed]
            self._partial = buf[needed:]
        played = bytes(out)
        out += b"\x00" * (needed - len(out))
        outdata[:] = bytes(out)
        if self.on_played is not None:
            self.on_played(bytes(out), self.rate)
        if played and self.on_level is not None:
            self.on_level(played)
