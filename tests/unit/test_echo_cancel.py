"""Echo cancellation (experimental): the assistant's own voice is removed from the mic."""

from __future__ import annotations

import numpy as np
import pytest

from shilex.audio.echo import EchoCanceller

pytest.importorskip("livekit.rtc")

RATE, OUT_RATE = 16_000, 24_000


def speech_like(seconds: float, rate: int, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    t = np.arange(int(seconds * rate)) / rate
    return (rng.standard_normal(t.size) * 0.3 * (0.5 + 0.5 * np.sin(2 * np.pi * 1.3 * t))).astype(
        np.float32
    )


def pcm(x: np.ndarray) -> bytes:
    return (np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes()


def rms(b: bytes) -> float:
    return float(np.sqrt(np.mean((np.frombuffer(b, np.int16) / 32767.0) ** 2)))


def test_the_assistants_voice_is_removed_from_the_mic():
    echo = EchoCanceller(lambda: True)
    voice = speech_like(6, OUT_RATE)  # what the speaker plays (24 kHz, like Gemini)
    heard = np.interp(np.arange(6 * RATE) * OUT_RATE / RATE, np.arange(voice.size), voice)
    delay = int(0.03 * RATE)
    mic = np.concatenate([np.zeros(delay), heard[:-delay]]).astype(np.float32) * 0.6
    before = after = 0.0
    for i in range(300):  # 20 ms blocks, as the devices deliver them
        echo.reference(pcm(voice[i * 480 : (i + 1) * 480]), OUT_RATE)
        block = pcm(mic[i * 320 : (i + 1) * 320])
        cleaned = echo.clean(block)
        assert len(cleaned) == len(block)
        if i >= 150:  # after the canceller has adapted
            before += rms(block)
            after += rms(cleaned)
    assert 20 * np.log10(before / after) > 20  # at least 20 dB quieter


def test_off_means_untouched():
    echo = EchoCanceller(lambda: False)
    block = pcm(speech_like(0.02, RATE))
    assert echo.clean(block) == block and not echo.active


def test_with_echo_cancellation_the_mic_stays_open_while_speaking():
    from types import SimpleNamespace

    from shilex.audio.route import AudioRoute

    voice = SimpleNamespace(
        half_duplex=True, headphones_auto=True, output_device="MacBook Air Speakers",
        input_device=None, listen_timeout_s=45, echo_cancel=False,
    )  # fmt: skip
    settings = SimpleNamespace(current=SimpleNamespace(voice=voice))
    route = AudioRoute(settings)  # type: ignore[arg-type]
    assert route.voice_options().half_duplex  # speakers: the mic is ignored while speaking
    voice.echo_cancel = True
    assert not route.voice_options().half_duplex  # now the user can talk over it
