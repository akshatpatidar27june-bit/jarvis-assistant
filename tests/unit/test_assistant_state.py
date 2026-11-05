import asyncio
from datetime import datetime

from shilex.ai.events import Activity, ConnectionStateChanged, ConnState, ConversationActivity
from shilex.app.assistant_state import AssistantState, AssistantStateMachine
from shilex.core.events import EventBus
from shilex.safety.confirmation import (
    ConfirmationPreview,
    ConfirmationRequested,
    ConfirmationResolved,
    ConfirmationSnapshot,
    ConfirmationState,
)
from shilex.safety.risk import RiskLevel
from shilex.tasks.model import TaskChange, TaskSnapshot, TaskState, TaskUpdated


def task(state, id="t1"):
    return TaskUpdated(
        change=TaskChange.STATE,
        task=TaskSnapshot(
            id=id, title="x", tool_id=None, state=state, steps=(), created_at=datetime.now()
        ),
    )


def cfm(state):
    return ConfirmationSnapshot(
        id="c1",
        task_id=None,
        tool_id="t",
        risk=RiskLevel.DESTRUCTIVE,
        preview=ConfirmationPreview(title="x"),
        state=state,
        allowed_origins=(),
        created_at=datetime.now(),
        expires_at=datetime.now(),
    )


async def test_priorities():
    bus = EventBus()
    sm = AssistantStateMachine(bus, asyncio.get_running_loop())
    act = lambda a: bus.publish(ConversationActivity(activity=a))  # noqa: E731
    assert sm.state is AssistantState.IDLE
    act(Activity.LISTENING_ON)
    assert sm.state is AssistantState.LISTENING
    act(Activity.USER_TURN_ENDED)
    assert sm.state is AssistantState.THINKING
    bus.publish(task(TaskState.RUNNING))
    assert sm.state is AssistantState.EXECUTING
    bus.publish(ConfirmationRequested(request=cfm(ConfirmationState.PENDING)))
    assert sm.state is AssistantState.AWAITING_CONFIRMATION
    bus.publish(ConfirmationResolved(request=cfm(ConfirmationState.APPROVED)))
    bus.publish(task(TaskState.COMPLETED))
    assert sm.state is AssistantState.THINKING  # model still owes a reply
    act(Activity.ASSISTANT_SPEAKING)
    assert sm.state is AssistantState.SPEAKING
    act(Activity.ASSISTANT_DONE)
    assert sm.state is AssistantState.SUCCESS  # brief flash after the completed task
    bus.publish(ConnectionStateChanged(service="ai", state=ConnState.BACKOFF, detail="x"))
    assert sm.state is AssistantState.OFFLINE


async def test_success_and_error_flashes_expire(monkeypatch):
    import shilex.app.assistant_state as mod

    monkeypatch.setattr(mod, "FLASH_S", 0.02)
    monkeypatch.setattr(mod, "ERROR_HOLD_S", 0.04)
    bus = EventBus()
    sm = AssistantStateMachine(bus, asyncio.get_running_loop())
    bus.publish(task(TaskState.RUNNING))
    bus.publish(task(TaskState.COMPLETED))
    assert sm.state is AssistantState.SUCCESS
    await asyncio.sleep(0.05)
    assert sm.state is AssistantState.IDLE
    bus.publish(task(TaskState.FAILED, id="t2"))
    assert sm.state is AssistantState.ERROR
    await asyncio.sleep(0.08)
    assert sm.state is AssistantState.IDLE
