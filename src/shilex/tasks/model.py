"""Task data model and the event that carries it."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from shilex.core.events import EventPayload


class TaskState(StrEnum):
    CREATED = "created"
    RUNNING = "running"
    WAITING_CONFIRMATION = "waiting_confirmation"
    RETRYING = "retrying"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"

    @property
    def finished(self) -> bool:
        return self in _FINISHED


_FINISHED = {TaskState.COMPLETED, TaskState.FAILED, TaskState.CANCELLED}


class StepState(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    WAITING = "waiting"
    DONE = "done"
    FAILED = "failed"
    SKIPPED = "skipped"


class TaskChange(StrEnum):
    """What changed in a ``task.updated`` event (STEP_* mirror the product spec)."""

    CREATED = "created"
    STATE = "state"
    STEP_STARTED = "step_started"
    STEP_COMPLETED = "step_completed"
    STEP_FAILED = "step_failed"
    STEP_DETAIL = "step_detail"


class StepSnapshot(BaseModel):
    model_config = ConfigDict(frozen=True)

    position: int
    label: str
    state: StepState
    detail: str | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None


class TaskSnapshot(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    title: str
    tool_id: str | None
    state: TaskState
    steps: tuple[StepSnapshot, ...]
    created_at: datetime
    finished_at: datetime | None = None
    error: str | None = None
    correlation_id: str | None = None


class TaskUpdated(EventPayload):
    event_type: ClassVar[str] = "task.updated"

    change: TaskChange
    task: TaskSnapshot
