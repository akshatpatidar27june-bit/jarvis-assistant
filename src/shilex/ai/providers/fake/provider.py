"""Scripted provider for tests and offline UI development.

It has no intelligence: a test (or the developer console) pushes provider
events in, and everything the app sends out is recorded. It is only
selectable with developer mode on.
"""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

from shilex.ai.provider import (
    HealthReport,
    ProviderError,
    ProviderEvent,
    SessionConfig,
)

_CLOSE = object()


@dataclass
class Sent:
    audio_chunks: int = 0
    audio_stream_ends: int = 0
    video_frames: int = 0
    texts: list[str] = field(default_factory=list)
    tool_results: list[tuple[str, str, dict[str, Any]]] = field(default_factory=list)


class ScriptedProvider:
    name = "scripted"

    def __init__(self) -> None:
        self.sent = Sent()
        self.connects: list[tuple[SessionConfig, str | None]] = []
        self.fail_next_connects: list[ProviderError] = []
        self._queue: asyncio.Queue[object] = asyncio.Queue()
        self._connected = False
        self.connected_event = asyncio.Event()

    # -- test controls ------------------------------------------------------

    def push(self, *events: ProviderEvent) -> None:
        for event in events:
            self._queue.put_nowait(event)

    def drop_connection(self, error: ProviderError | None = None) -> None:
        self._queue.put_nowait(error if error is not None else _CLOSE)

    # -- provider protocol --------------------------------------------------

    async def connect(self, config: SessionConfig, resume_handle: str | None = None) -> None:
        if self.fail_next_connects:
            raise self.fail_next_connects.pop(0)
        self.connects.append((config, resume_handle))
        self._connected = True
        self.connected_event.set()

    async def disconnect(self) -> None:
        self._connected = False
        self.connected_event.clear()

    async def send_audio(self, pcm: bytes) -> None:
        self.sent.audio_chunks += 1

    async def end_audio_stream(self) -> None:
        self.sent.audio_stream_ends += 1

    async def send_text(self, text: str) -> None:
        self.sent.texts.append(text)

    async def send_video_frame(self, jpeg: bytes) -> None:
        self.sent.video_frames += 1

    async def send_tool_result(self, call_id: str, name: str, result: dict[str, Any]) -> None:
        self.sent.tool_results.append((call_id, name, result))

    async def events(self) -> AsyncIterator[ProviderEvent]:
        while self._connected:
            item = await self._queue.get()
            if item is _CLOSE:
                return
            if isinstance(item, ProviderError):
                raise item
            yield item  # type: ignore[misc]

    async def health_check(self, model: str) -> HealthReport:
        return HealthReport(True, "scripted provider")
