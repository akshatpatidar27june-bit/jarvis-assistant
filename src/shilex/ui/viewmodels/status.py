"""Top status bar + assistant core state."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QObject, Signal

from shilex.branding import (
    APP_DISPLAY_NAME,
    ASSISTANT_NAME,
    GOOGLE_SIGN_IN,
    LICENSE_VERSION,
    PRIVACY_URL,
    TERMS_URL,
)
from shilex.ui.viewmodels.base import EventHandler, prop


class StatusViewModel(QObject, EventHandler):
    changed = Signal()
    levelsChanged = Signal()

    appName = prop("appName", str, changed)
    assistantName = prop("assistantName", str, changed)
    googleSignIn = prop("googleSignIn", bool, changed)
    termsUrl = prop("termsUrl", str, changed)
    privacyUrl = prop("privacyUrl", str, changed)
    licenseVersion = prop("licenseVersion", str, changed)
    assistantState = prop("assistantState", str, changed)
    stateDetail = prop("stateDetail", str, changed)
    connectionState = prop("connectionState", str, changed)
    connectionDetail = prop("connectionDetail", str, changed)
    retryIn = prop("retryIn", float, changed)
    needsSetup = prop("needsSetup", bool, changed)
    listening = prop("listening", bool, changed)
    screenActive = prop("screenActive", bool, changed)
    screenPaused = prop("screenPaused", str, changed)
    gesturesActive = prop("gesturesActive", bool, changed)
    handVisible = prop("handVisible", bool, changed)
    gestureSerial = prop("gestureSerial", int, changed)
    lastGesture = prop("lastGesture", str, changed)
    snapshotSerial = prop("snapshotSerial", int, changed)
    volumeLevel = prop("volumeLevel", int, changed)
    volumeMuted = prop("volumeMuted", bool, changed)
    volumeSerial = prop("volumeSerial", int, changed)
    mediaPlaying = prop("mediaPlaying", bool, changed)
    userSpeaking = prop("userSpeaking", bool, changed)
    model = prop("model", str, changed)
    version = prop("version", str, changed)
    osName = prop("osName", str, changed)
    micLevel = prop("micLevel", float, levelsChanged)
    speakerLevel = prop("speakerLevel", float, levelsChanged)

    def __init__(self) -> None:
        super().__init__()
        self._appName = APP_DISPLAY_NAME
        self._assistantName = ASSISTANT_NAME
        self._googleSignIn = GOOGLE_SIGN_IN
        self._termsUrl = TERMS_URL
        self._privacyUrl = PRIVACY_URL
        self._licenseVersion = LICENSE_VERSION
        self._assistantState = "idle"
        self._stateDetail = ""
        self._connectionState = "standby"
        self._connectionDetail = ""
        self._retryIn = 0.0
        self._needsSetup = False
        self._listening = False
        self._screenActive = False
        self._screenPaused = ""
        self._gesturesActive = False
        self._handVisible = False
        self._gestureSerial = 0
        self._lastGesture = ""
        self._snapshotSerial = 0
        self._volumeLevel = 0
        self._volumeMuted = False
        self._volumeSerial = 0
        self._mediaPlaying = False
        self._userSpeaking = False
        self._model = ""
        self._version = ""
        self._osName = ""
        self._micLevel = 0.0
        self._speakerLevel = 0.0

    def apply_snapshot(self, snapshot: dict[str, Any]) -> None:
        self._assistantState = snapshot["assistant_state"]
        self._connectionState = snapshot["connection_state"]
        self._listening = snapshot["listening"]
        self._screenActive = snapshot.get("screen_active", False)
        self._gesturesActive = snapshot.get("gestures_active", False)
        self._model = snapshot["settings"]["ai"]["model"]
        self._version = snapshot["version"]
        self._osName = snapshot["os"]
        gemini = next((c for c in snapshot["connectors"] if c["id"] == "gemini"), None)
        self._needsSetup = gemini is not None and gemini["state"] == "disconnected"
        self.changed.emit()

    def handle(self, event_type: str, payload: dict[str, Any]) -> None:
        if event_type == "audio.level":
            if payload["source"] == "mic":
                self._micLevel = payload["level"]
            else:
                self._speakerLevel = payload["level"]
            self.levelsChanged.emit()
            return
        if event_type == "screen.snapshot":
            self._snapshotSerial += 1
        elif event_type == "volume.changed":
            self._volumeLevel = payload["level"]
            self._volumeMuted = payload["muted"]
            self._volumeSerial += 1
        elif event_type == "screen.state":
            self._screenActive = payload["active"]
            self._screenPaused = payload.get("paused", "")
        elif event_type == "gestures.state":
            self._gesturesActive = payload["active"]
            self._handVisible = payload.get("hand_visible", False)
        elif event_type == "gestures.fired":
            self._lastGesture = payload["gesture"]
            self._gestureSerial += 1
        elif event_type == "media.playback":
            self._mediaPlaying = payload["playing"]
        elif event_type == "assistant.state_changed":
            self._assistantState = payload["state"]
            self._stateDetail = payload.get("detail", "")
        elif event_type == "connection.state_changed" and payload["service"] == "ai":
            self._connectionState = payload["state"]
            self._connectionDetail = payload.get("detail", "")
            self._retryIn = float(payload.get("retry_in_s") or 0.0)
        elif event_type == "conversation.activity":
            activity = payload["activity"]
            if activity in ("listening_on", "listening_off"):
                self._listening = activity == "listening_on"
                self._userSpeaking = False
            elif activity == "user_speaking":
                self._userSpeaking = True
            elif activity == "user_turn_ended":
                self._userSpeaking = False
        elif event_type == "settings.changed":
            return  # model name refreshed via snapshot by the bridge
        else:
            return
        self.changed.emit()

    def set_needs_setup(self, value: bool) -> None:
        if value != self._needsSetup:
            self._needsSetup = value
            self.changed.emit()

    def set_model(self, model: str) -> None:
        if model != self._model:
            self._model = model
            self.changed.emit()
