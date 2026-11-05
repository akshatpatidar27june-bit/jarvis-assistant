"""Derives the single user-facing assistant state from bus events.

Priority (highest first): waiting for confirmation, error (brief), executing,
offline, speaking, thinking, success (brief), listening, idle. Desktop UI and
the future phone dashboard both render this one state.
"""

from __future__ import annotations

import asyncio
from enum import StrEnum
from typing import ClassVar

from shilex.ai.events import (
    Activity,
    ConnectionStateChanged,
    ConnState,
    ConversationActivity,
    UserNotice,
)
from shilex.core.events import Event, EventBus, EventPayload
from shilex.safety.confirmation import ConfirmationRequested, ConfirmationResolved
from shilex.tasks.model import TaskState, TaskUpdated

FLASH_S = 1.5
ERROR_HOLD_S = 6.0


class AssistantState(StrEnum):
    IDLE = "idle"
    LISTENING = "listening"
    THINKING = "thinking"
    SPEAKING = "speaking"
    EXECUTING = "executing"
    AWAITING_CONFIRMATION = "awaiting_confirmation"
    SUCCESS = "success"
    ERROR = "error"
    OFFLINE = "offline"


class AssistantStateChanged(EventPayload):
    event_type: ClassVar[str] = "assistant.state_changed"
    state: AssistantState
    previous: AssistantState
    detail: str = ""


_OFFLINE_STATES = {ConnState.OFFLINE, ConnState.BACKOFF, ConnState.RECONNECTING}


class AssistantStateMachine:
    def __init__(self, bus: EventBus, loop: asyncio.AbstractEventLoop) -> None:
        self._bus = bus
        self._loop = loop
        self.state = AssistantState.IDLE
        self._listening = False
        self._thinking = False
        self._speaking = False
        self._ai_offline = False
        self._offline_detail = ""
        self._running_tasks: set[str] = set()
        self._pending_confirmations: set[str] = set()
        self._success_until = 0.0
        self._error_until = 0.0
        self._error_detail = ""
        bus.subscribe(
            self._on_event,
            types={
                ConnectionStateChanged.event_type,
                ConversationActivity.event_type,
                TaskUpdated.event_type,
                ConfirmationRequested.event_type,
                ConfirmationResolved.event_type,
                UserNotice.event_type,
            },
        )

    def _on_event(self, event: Event) -> None:
        payload = event.payload
        now = self._loop.time()
        if isinstance(payload, ConnectionStateChanged) and payload.service == "ai":
            self._ai_offline = payload.state in _OFFLINE_STATES
            self._offline_detail = payload.detail
        elif isinstance(payload, ConversationActivity):
            self._apply_activity(payload.activity)
        elif isinstance(payload, TaskUpdated):
            task = payload.task
            if task.state in (TaskState.RUNNING, TaskState.RETRYING, TaskState.CREATED):
                self._running_tasks.add(task.id)
            else:
                self._running_tasks.discard(task.id)
                if task.state is TaskState.COMPLETED:
                    self._flash_success(now)
                elif task.state is TaskState.FAILED:
                    self._flash_error(now, task.error or "Task failed")
        elif isinstance(payload, ConfirmationRequested):
            self._pending_confirmations.add(payload.request.id)
        elif isinstance(payload, ConfirmationResolved):
            self._pending_confirmations.discard(payload.request.id)
        elif isinstance(payload, UserNotice) and payload.level == "error":
            self._flash_error(now, payload.message)
        self._recompute()

    def _apply_activity(self, activity: Activity) -> None:
        if activity is Activity.LISTENING_ON:
            self._listening = True
        elif activity is Activity.LISTENING_OFF:
            self._listening = False
        elif activity is Activity.USER_SPEAKING:
            self._thinking = False
        elif activity is Activity.USER_TURN_ENDED:
            self._thinking = True
        elif activity is Activity.ASSISTANT_SPEAKING:
            self._speaking, self._thinking = True, False
        elif activity in (Activity.ASSISTANT_DONE, Activity.INTERRUPTED):
            self._speaking = False
            self._thinking = False

    def _flash_success(self, now: float) -> None:
        self._success_until = now + FLASH_S
        self._loop.call_later(FLASH_S + 0.01, self._recompute)

    def _flash_error(self, now: float, detail: str) -> None:
        self._error_until = now + ERROR_HOLD_S
        self._error_detail = detail
        self._loop.call_later(ERROR_HOLD_S + 0.01, self._recompute)

    def _compute(self) -> tuple[AssistantState, str]:
        now = self._loop.time()
        if self._pending_confirmations:
            return AssistantState.AWAITING_CONFIRMATION, ""
        if now < self._error_until:
            return AssistantState.ERROR, self._error_detail
        if self._running_tasks:
            return AssistantState.EXECUTING, ""
        if self._ai_offline:
            return AssistantState.OFFLINE, self._offline_detail
        if self._speaking:
            return AssistantState.SPEAKING, ""
        if self._thinking:
            return AssistantState.THINKING, ""
        if now < self._success_until:
            return AssistantState.SUCCESS, ""
        if self._listening:
            return AssistantState.LISTENING, ""
        return AssistantState.IDLE, ""

    def _recompute(self) -> None:
        state, detail = self._compute()
        if state is not self.state:
            previous, self.state = self.state, state
            self._bus.publish(AssistantStateChanged(state=state, previous=previous, detail=detail))
