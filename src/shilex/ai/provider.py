"""Realtime model provider contract.

Nothing outside ``ai/providers/<name>/`` may import a vendor SDK. The rest of
the app talks to providers only through this protocol and these events.
"""

from __future__ import annotations

from collections.abc import AsyncIterator, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from shilex.tools.registry import ModelToolDeclaration

INPUT_SAMPLE_RATE = 16_000  # PCM16 mono sent to the model
OUTPUT_SAMPLE_RATE = 24_000  # PCM16 mono received from the model


@dataclass(frozen=True)
class SessionConfig:
    model: str
    system_instruction: str
    tools: Sequence[ModelToolDeclaration] = ()
    voice: str | None = None
    web_search: bool = True
    # Speech recognition hints: expected languages (BCP-47) and words to get right.
    languages: Sequence[str] = ()
    vocabulary: Sequence[str] = ()


@dataclass(frozen=True)
class HealthReport:
    ok: bool
    detail: str
    latency_ms: int | None = None
    needs_user_action: bool = False


# -- provider events -----------------------------------------------------------


@dataclass(frozen=True)
class AudioOut:
    pcm: bytes
    sample_rate: int = OUTPUT_SAMPLE_RATE


@dataclass(frozen=True)
class InputTranscript:
    text: str  # incremental chunk


@dataclass(frozen=True)
class OutputTranscript:
    text: str  # incremental chunk


@dataclass(frozen=True)
class ToolCallRequested:
    call_id: str
    name: str
    args: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ToolCallCancelled:
    call_ids: tuple[str, ...]


@dataclass(frozen=True)
class TurnComplete:
    pass


@dataclass(frozen=True)
class Interrupted:
    pass


@dataclass(frozen=True)
class SessionEnding:
    """Server will close soon (e.g. connection lifetime limit)."""

    time_left_s: float | None


@dataclass(frozen=True)
class ResumeHandleUpdated:
    handle: str


ProviderEvent = (
    AudioOut
    | InputTranscript
    | OutputTranscript
    | ToolCallRequested
    | ToolCallCancelled
    | TurnComplete
    | Interrupted
    | SessionEnding
    | ResumeHandleUpdated
)


# -- errors ------------------------------------------------------------------------


class ProviderError(Exception):
    """Base for provider failures. ``retryable`` drives the supervisor."""

    retryable = True

    def __init__(self, message: str, *, user_message: str | None = None) -> None:
        super().__init__(message)
        self.user_message = user_message or "Connection to the AI was interrupted."


class ProviderAuthError(ProviderError):
    retryable = False


class ProviderConfigError(ProviderError):
    retryable = False


class ProviderQuotaError(ProviderError):
    """Plan/quota limit reached; retrying immediately would not help."""

    retryable = False


class ProviderDisconnected(ProviderError):
    pass


class RealtimeProvider(Protocol):
    name: str

    async def connect(self, config: SessionConfig, resume_handle: str | None = None) -> None: ...
    async def disconnect(self) -> None: ...
    async def send_audio(self, pcm: bytes) -> None: ...
    async def end_audio_stream(self) -> None: ...
    async def send_text(self, text: str) -> None: ...
    async def send_video_frame(self, jpeg: bytes) -> None: ...
    async def send_tool_result(self, call_id: str, name: str, result: dict[str, Any]) -> None: ...
    def events(self) -> AsyncIterator[ProviderEvent]:
        """Yields events until the connection closes; raises ProviderError on failure."""
        ...

    async def health_check(self, model: str) -> HealthReport: ...
