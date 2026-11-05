from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from shilex.core.clock import FakeClock
from shilex.core.events import EventBus
from shilex.tasks.engine import TaskEngine
from shilex.tasks.model import StepState, TaskChange, TaskState


def make():
    bus = EventBus()
    events = []
    bus.subscribe(events.append, types={"task.updated"})
    clock = FakeClock(datetime(2026, 10, 6, tzinfo=ZoneInfo("UTC")))
    return TaskEngine(bus, clock), events


def test_lifecycle_and_events():
    engine, events = make()
    task = engine.create("Send WhatsApp", planned_steps=["Open", "Send", "Verify"])
    task.start()
    with task.step("Open"):
        pass
    task.await_confirmation()
    assert task.state is TaskState.WAITING_CONFIRMATION
    task.confirmation_resolved(True)
    task.start()
    with task.step("Send"):
        task.note("typing")
    task.complete()
    changes = [e.payload.change for e in events]
    assert changes[0] is TaskChange.CREATED
    assert TaskChange.STEP_DETAIL in changes
    final = events[-1].payload.task
    assert final.state is TaskState.COMPLETED
    assert [s.state for s in final.steps][:2] == [StepState.DONE, StepState.DONE]
    assert engine.active() == [] and engine.recent()[0].id == task.id


def test_failed_step_marks_failure_and_reraises():
    engine, _ = make()
    task = engine.create("x")
    task.start()
    with pytest.raises(ValueError), task.step("Boom"):
        raise ValueError
    assert task.steps[0].state is StepState.FAILED


def test_finished_task_ignores_further_changes():
    engine, _ = make()
    task = engine.create("x")
    task.cancel("stop")
    task.start()
    task.complete()
    assert task.state is TaskState.CANCELLED


def test_cancel_all_skips_pending_steps():
    engine, _ = make()
    task = engine.create("x", planned_steps=["a", "b"])
    engine.cancel_all("Stopped")
    assert task.state is TaskState.CANCELLED
    assert all(s.state is StepState.SKIPPED for s in task.steps)
