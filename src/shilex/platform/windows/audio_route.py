"""The default output device on Windows (Core Audio via pycaw), and whether it is
headphones. CI-tested only."""

from __future__ import annotations

from typing import Any

from shilex.audio.route import OutputRoute, looks_like_headphones
from shilex.platform.windows.com import ensure_com

_FORM_FACTOR = "{1DA5D803-D492-4EDD-8C23-E0C0FFEE7F0E} 0"  # PKEY_AudioEndpoint_FormFactor
_HEADPHONES, _HEADSET = 3, 5


def default_output() -> OutputRoute | None:
    from pycaw.pycaw import AudioUtilities

    ensure_com()
    speakers: Any = AudioUtilities.GetSpeakers()
    if speakers is None:
        return None
    device = (
        speakers if hasattr(speakers, "FriendlyName") else AudioUtilities.CreateDevice(speakers)
    )
    name = str(getattr(device, "FriendlyName", "") or "")
    if not name:
        return None
    properties = getattr(device, "properties", None) or {}
    form = next((v for k, v in properties.items() if str(k).upper() == _FORM_FACTOR), None)
    jack = form in (_HEADPHONES, _HEADSET)
    transport = "bluetooth" if "bluetooth" in name.lower() else ""
    return OutputRoute(name, looks_like_headphones(name, transport, jack))
