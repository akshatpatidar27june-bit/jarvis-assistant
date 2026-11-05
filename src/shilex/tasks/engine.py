"""Task lifecycle management.

All mutations happen on the core event loop thread, so no locking is needed.
Every mutation publishes a ``task.updated`` event carrying the full snapshot —
small enough to be cheap, and lets late subscribers render without history.
"""

from __future__ import annotations

import asyncio
import logging
from collections import deque
from collections.abc import Iterator, Sequence
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from typing import Protocol

from shilex.core.clock import Clock
from shilex.core.events import EventBus
from shilex.core.ids import new_id
from shilex.tasks.model import (
    StepSnapshot,
    StepState,
    TaskChange,
    TaskSnapshot,
    TaskState,
    TaskUpdated,
)

log = logging.getLogger(__name__)

_RECENT_LIMIT = 50


class TaskSink(Protocol):
    """Persists finished tasks (implemented by the storage layer)."""

    async def save(self, task: TaskSnapshot) -> None: ...


class ProgressReporter(Protocol):
    """The narrow interface a tool sees for publishing progress."""

    def step(self, label: str) -> AbstractContextManager[None]: ...
    def note(self, detail: str) -> None: ...
    def retrying(self, attempt: int, reason: str) -> None: ...


@dataclass
class _Step:
    label: str
    state: StepState = StepState.PENDING
    detail: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None


@dataclass
class TaskHandle:
    id: str
    title: str
    tool_id: str | None
    correlation_id: str | None
    created_at: datetime
    _engine: TaskEngine
    state: TaskState = TaskState.CREATED
    steps: list[_Step] = field(default_factory=list)
    error: str | None = None
    finished_at: datetime | None = None
    _current: _Step | None = None

    # -- tool-facing -------------------------------------------------------

    @contextmanager
    def step(self, label: str) -> Iterator[None]:
        step = self._find_or_add(label)
        step.state = StepState.RUNNING
        step.started_at = self._engine.clock.now()
        self._current = step
        self._emit(TaskChange.STEP_STARTED)
        try:
            yield
        except BaseException as exc:
            step.state = StepState.FAILED
            step.detail = step.detail or type(exc).__name__
            step.finished_at = self._engine.clock.now()
            self._emit(TaskChange.STEP_FAILED)
            raise
        else:
            step.state = StepState.DONE
            step.finished_at = self._engine.clock.now()
            self._emit(TaskChange.STEP_COMPLETED)
        finally:
            self._current = None

    def note(self, detail: str) -> None:
        if self._current is not None:
            self._current.detail = detail
            self._emit(TaskChange.STEP_DETAIL)

    def retrying(self, attempt: int, reason: str) -> None:
        self._set_state(TaskState.RETRYING)
        if self._current is not None:
            self._current.detail = f"Retry {attempt}: {reason}"
        self._set_state(TaskState.RUNNING)

    # -- executor-facing ---------------------------------------------------

    def start(self) -> None:
        self._set_state(TaskState.RUNNING)

    def rename(self, title: str) -> None:
        if title != self.title:
            self.title = title
            self._emit(TaskChange.STATE)

    def await_confirmation(self, label: str = "Waiting for confirmation") -> None:
        step = self._find_or_add(label)
        step.state = StepState.WAITING
        self._set_state(TaskState.WAITING_CONFIRMATION)

    def confirmation_resolved(
        self, approved: bool, label: str = "Waiting for confirmation"
    ) -> None:
        step = self._find_or_add(label)
        step.state = StepState.DONE if approved else StepState.FAILED
        step.detail = "Approved" if approved else "Not approved"
        step.finished_at = self._engine.clock.now()

    def complete(self) -> None:
        self._finish(TaskState.COMPLETED, None)

    def fail(self, error: str) -> None:
        self._finish(TaskState.FAILED, error)

    def cancel(self, reason: str = "Cancelled") -> None:
        self._finish(TaskState.CANCELLED, reason)

    def snapshot(self) -> TaskSnapshot:
        return TaskSnapshot(
            id=self.id,
            title=self.title,
            tool_id=self.tool_id,
            state=self.state,
            steps=tuple(
                StepSnapshot(
                    position=i,
                    label=s.label,
                    state=s.state,
                    detail=s.detail,
                    started_at=s.started_at,
                    finished_at=s.finished_at,
                )
                for i, s in enumerate(self.steps)
            ),
            created_at=self.created_at,
            finished_at=self.finished_at,
            error=self.error,
            correlation_id=self.correlation_id,
        )

    # -- internals ---------------------------------------------------------

    def _find_or_add(self, label: str) -> _Step:
        for step in self.steps:
            if step.label == label and step.state in (StepState.PENDING, StepState.WAITING):
                return step
        step = _Step(label)
        self.steps.append(step)
        return step

    def _set_state(self, state: TaskState) -> None:
        if self.state.finished:
            log.warning("ignoring %s on finished task %s", state, self.id)
            return
        if state != self.state:
            self.state = state
            self._emit(TaskChange.STATE)

    def _finish(self, state: TaskState, error: str | None) -> None:
        if self.state.finished:
            return
        for step in self.steps:
            if step.state in (StepState.PENDING, StepState.WAITING, StepState.RUNNING):
                step.state = StepState.SKIPPED if state != TaskState.COMPLETED else step.state
        self.error = error
        self.finished_at = self._engine.clock.now()
        self._set_state(state)
        self._engine._on_finished(self)

    def _emit(self, change: TaskChange) -> None:
        self._engine.bus.publish(
            TaskUpdated(change=change, task=self.snapshot()), correlation_id=self.correlation_id
        )


class TaskEngine:
    def __init__(self, bus: EventBus, clock: Clock, sink: TaskSink | None = None) -> None:
        self.bus = bus
        self.clock = clock
        self._sink = sink
        self._active: dict[str, TaskHandle] = {}
        self._recent: deque[TaskSnapshot] = deque(maxlen=_RECENT_LIMIT)
        self._pending_saves: set[asyncio.Task[None]] = set()

    def create(
        self,
        title: str,
        *,
        tool_id: str | None = None,
        planned_steps: Sequence[str] = (),
        correlation_id: str | None = None,
    ) -> TaskHandle:
        handle = TaskHandle(
            id=new_id("task"),
            title=title,
            tool_id=tool_id,
            correlation_id=correlation_id,
            created_at=self.clock.now(),
            _engine=self,
            steps=[_Step(label) for label in planned_steps],
        )
        self._active[handle.id] = handle
        handle._emit(TaskChange.CREATED)
        return handle

    def active(self) -> list[TaskSnapshot]:
        return [h.snapshot() for h in self._active.values()]

    def recent(self) -> list[TaskSnapshot]:
        return list(self._recent)

    def cancel_all(self, reason: str) -> None:
        for handle in list(self._active.values()):
            handle.cancel(reason)

    def _on_finished(self, handle: TaskHandle) -> None:
        self._active.pop(handle.id, None)
        snap = handle.snapshot()
        self._recent.appendleft(snap)
        if self._sink is None:
            return
        try:
            task = asyncio.get_running_loop().create_task(self._sink.save(snap))
        except RuntimeError:
            return
        self._pending_saves.add(task)
        task.add_done_callback(self._save_done)

    def _save_done(self, task: asyncio.Task[None]) -> None:
        self._pending_saves.discard(task)
        if not task.cancelled() and task.exception() is not None:
            log.error("failed to persist task", exc_info=task.exception())
