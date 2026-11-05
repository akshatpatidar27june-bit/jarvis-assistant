"""Accumulates streamed transcription chunks into per-turn transcript events."""

from __future__ import annotations

from collections.abc import Callable
from typing import Literal

from shilex.ai.events import TranscriptUpdated
from shilex.core.events import EventBus
from shilex.core.ids import new_id

Role = Literal["user", "assistant"]


class _Turn:
    def __init__(self) -> None:
        self.id = new_id("turn")
        self.parts: list[str] = []

    @property
    def text(self) -> str:
        return " ".join("".join(self.parts).split())


class TranscriptAccumulator:
    def __init__(self, bus: EventBus, on_final: Callable[[Role, str], None] | None = None) -> None:
        self._bus = bus
        self._open: dict[Role, _Turn] = {}
        self._on_final = on_final

    def append(self, role: Role, chunk: str) -> None:
        if not chunk:
            return
        turn = self._open.setdefault(role, _Turn())
        turn.parts.append(chunk)
        self._bus.publish(
            TranscriptUpdated(role=role, turn_id=turn.id, text=turn.text, final=False)
        )

    def add_complete(self, role: Role, text: str) -> None:
        """A whole utterance at once (typed text)."""
        self.finish(role)
        self.append(role, text)
        self.finish(role)

    def finish(self, role: Role) -> None:
        turn = self._open.pop(role, None)
        if turn is None or not turn.text:
            return
        self._bus.publish(TranscriptUpdated(role=role, turn_id=turn.id, text=turn.text, final=True))
        if self._on_final is not None:
            self._on_final(role, turn.text)

    def current_user_turn_id(self) -> str | None:
        turn = self._open.get("user")
        return turn.id if turn else None

    def finish_all(self) -> None:
        self.finish("user")
        self.finish("assistant")
