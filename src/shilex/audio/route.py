"""Where the sound goes: the chosen devices, and whether headphones are in use.

PortAudio reads the device list (and the system default) once, when it starts.
So when the user picks another device, or plugs in / connects headphones, every
stream is closed, PortAudio re-reads the devices, and the streams reopen.

With headphones the assistant can't hear itself, so "ignore the mic while
speaking" is lifted automatically (if allowed) and the user can interrupt by voice.
"""

from __future__ import annotations

import logging
import sys
from dataclasses import dataclass

from shilex.audio.devices import PORTAUDIO_LOCK, resolve_device
from shilex.audio.echo import EchoCanceller
from shilex.audio.engine import VoiceOptions
from shilex.config.store import SettingsStore

log = logging.getLogger(__name__)

_HEADPHONE_WORDS = (
    "airpods", "headphone", "earphone", "headset", "buds", "earbud", "beats", "jabra",
    "bose qc", "wh-", "wf-", "hands-free", "handsfree",
)  # fmt: skip
_SPEAKER_WORDS = ("speaker", "soundbar", "tv", "display", "hdmi", "car", "boom", "jbl")


@dataclass(frozen=True)
class OutputRoute:
    """The system's default output right now."""

    name: str
    headphones: bool


def looks_like_headphones(name: str, transport: str = "", jack: bool = False) -> bool:
    """``transport`` is e.g. "bluetooth" or "usb"; ``jack`` = the headphone socket is in use."""
    lowered = name.lower()
    if jack or any(word in lowered for word in _HEADPHONE_WORDS):
        return True
    return transport == "bluetooth" and not any(word in lowered for word in _SPEAKER_WORDS)


def current_output() -> OutputRoute | None:
    """None when the platform can't tell."""
    try:
        if sys.platform == "darwin":
            from shilex.platform.macos.audio_route import default_output
        elif sys.platform == "win32":
            from shilex.platform.windows.audio_route import default_output
        else:
            return None
        return default_output()
    except Exception as exc:
        log.debug("couldn't read the audio output: %s", exc)
        return None


def refresh_portaudio() -> None:
    """Re-read the device list. Every stream must be closed first."""
    import sounddevice as sd

    with PORTAUDIO_LOCK:
        sd._terminate()
        sd._initialize()


class AudioRoute:
    """Resolved device indexes plus the headphone state, for the voice input."""

    def __init__(self, settings: SettingsStore) -> None:
        self._settings = settings
        self.echo = EchoCanceller(lambda: settings.current.voice.echo_cancel)
        self.input_index: int | None = None
        self.output_index: int | None = None
        self.output: OutputRoute | None = None

    def resolve(self) -> None:
        voice = self._settings.current.voice
        self.input_index = resolve_device(voice.input_device, want_input=True)
        self.output_index = resolve_device(voice.output_device, want_input=False)

    @property
    def headphones(self) -> bool:
        chosen = self._settings.current.voice.output_device
        if chosen:  # a device picked in Settings: judge by its name
            return looks_like_headphones(chosen)
        return self.output is not None and self.output.headphones

    def voice_options(self) -> VoiceOptions:
        voice = self._settings.current.voice
        # With headphones, or with the assistant's voice cancelled from the mic, the mic
        # can stay open while it speaks (so the user can interrupt).
        auto_off = (voice.headphones_auto and self.headphones) or self.echo.active
        return VoiceOptions(
            device=self.input_index,
            half_duplex=voice.half_duplex and not auto_off,
            listen_timeout_s=float(voice.listen_timeout_s),
        )
