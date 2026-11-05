"""Bus events published by the conversation / connection layer."""

from __future__ import annotations

from enum import StrEnum
from typing import ClassVar, Literal

from shilex.core.events import EventPayload


class ConnState(StrEnum):
    STANDBY = "standby"  # intentionally disconnected (idle timeout / not started)
    CONNECTING = "connecting"
    CONNECTED = "connected"
    DEGRADED = "degraded"  # connected but slow / not responding
    RECONNECTING = "reconnecting"
    BACKOFF = "backoff"  # waiting before the next attempt
    RECOVERED = "recovered"  # first message after a successful reconnect
    OFFLINE = "offline"  # repeated failures or a non-retryable problem


class ConnectionStateChanged(EventPayload):
    event_type: ClassVar[str] = "connection.state_changed"

    service: str  # "ai" for the realtime model; connectors use their own id
    state: ConnState
    detail: str = ""
    retry_in_s: float | None = None
    needs_user_action: bool = False


class TranscriptUpdated(EventPayload):
    event_type: ClassVar[str] = "transcript.updated"

    role: Literal["user", "assistant", "notice"]
    turn_id: str
    text: str
    final: bool


class Activity(StrEnum):
    LISTENING_ON = "listening_on"
    LISTENING_OFF = "listening_off"
    USER_SPEAKING = "user_speaking"
    USER_TURN_ENDED = "user_turn_ended"
    ASSISTANT_SPEAKING = "assistant_speaking"
    ASSISTANT_DONE = "assistant_done"
    INTERRUPTED = "interrupted"


class ConversationActivity(EventPayload):
    event_type: ClassVar[str] = "conversation.activity"
    activity: Activity


class AudioLevel(EventPayload):
    event_type: ClassVar[str] = "audio.level"
    lossy: ClassVar[bool] = True

    source: Literal["mic", "speaker"]
    level: float  # 0..1, perceptual


class UserNotice(EventPayload):
    """Something the user should see (errors include a useful next step)."""

    event_type: ClassVar[str] = "notice"

    level: Literal["info", "warning", "error"]
    message: str
    code: str = ""
