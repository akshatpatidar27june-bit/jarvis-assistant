"""Headphones lift "ignore the mic while speaking"; device changes reopen the streams."""

from __future__ import annotations

import pytest

from shilex.audio import route as route_mod
from shilex.audio.engine import VoiceInput
from shilex.audio.route import AudioRoute, OutputRoute, looks_like_headphones


@pytest.mark.parametrize(
    ("name", "transport", "jack", "expected"),
    [
        ("AirPods Pro", "bluetooth", False, True),
        ("Sony WH-1000XM5", "bluetooth", False, True),
        ("External Headphones", "built-in", False, True),
        ("MacBook Air Speakers", "built-in", True, True),  # the headphone jack
        ("MacBook Air Speakers", "built-in", False, False),
        ("JBL Flip 6", "bluetooth", False, False),
        ("Speakers (Realtek(R) Audio)", "", False, False),
    ],
)
def test_headphones_are_recognised(name, transport, jack, expected):
    assert looks_like_headphones(name, transport, jack) is expected


class Voice:
    def __init__(self, **values):
        self.input_device = None
        self.output_device = None
        self.half_duplex = True
        self.headphones_auto = True
        self.echo_cancel = False
        self.listen_timeout_s = 45
        self.__dict__.update(values)


class Settings:
    def __init__(self, **values):
        self.current = type("S", (), {"voice": Voice(**values)})()


def test_half_duplex_follows_the_headphones_unless_the_user_says_otherwise(monkeypatch):
    monkeypatch.setattr(route_mod, "resolve_device", lambda name, want_input: 7 if name else None)
    route = AudioRoute(Settings())  # type: ignore[arg-type]
    route.resolve()
    assert route.voice_options().half_duplex  # nothing known yet: stay safe
    route.output = OutputRoute("AirPods Pro", True)
    assert not route.voice_options().half_duplex
    route.output = OutputRoute("MacBook Air Speakers", False)
    assert route.voice_options().half_duplex
    manual = AudioRoute(Settings(headphones_auto=False))  # type: ignore[arg-type]
    manual.output = OutputRoute("AirPods Pro", True)
    assert manual.voice_options().half_duplex
    chosen = AudioRoute(Settings(output_device="Harshil's AirPods", input_device="Mic"))  # type: ignore[arg-type]
    chosen.resolve()
    chosen.output = OutputRoute("MacBook Air Speakers", False)  # Settings choice wins
    assert not chosen.voice_options().half_duplex and chosen.voice_options().device == 7


class Mic:
    def __init__(self):
        self.calls: list[str] = []

    def start(self, device, on_frame, on_error):
        self.calls.append(f"start {device}")

    def stop(self):
        self.calls.append("stop")


async def test_the_mic_reopens_on_the_new_device_only_if_it_was_on():
    from shilex.audio.engine import VoiceOptions
    from shilex.core.events import EventBus

    device = {"index": 1}
    mic = Mic()
    voice = VoiceInput(
        bus=EventBus(), sink=None, mic=mic, speaker_busy=lambda: False,  # type: ignore[arg-type]
        options=lambda: VoiceOptions(device=device["index"]), evidence=None,  # type: ignore[arg-type]
    )  # fmt: skip
    voice.start_listening()
    voice.reopen_mic(lambda: device.update(index=4))
    assert mic.calls == ["start 1", "stop", "start 4"] and voice.listening
    voice.stop_listening()
    mic.calls.clear()
    voice.reopen_mic(lambda: None)
    assert mic.calls == ["stop"]
    await voice.close()
