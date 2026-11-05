from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest

from shilex.core.clock import FakeClock
from shilex.core.events import EventBus
from shilex.personal.todo_tools import todo_tools
from shilex.personal.todos import Status, TodoList, View
from shilex.storage.database import Database
from shilex.tools.executor import Completed, Deferred, ToolCall
from tests.fakes.tools import make_harness


@pytest.fixture
async def setup(tmp_path):
    db = Database(tmp_path / "t.db")
    db.open()
    clock = FakeClock(datetime(2026, 10, 6, 20, 0, tzinfo=ZoneInfo("Asia/Kolkata")))
    bus = EventBus()
    changes = []
    bus.subscribe(changes.append, types={"todos.changed"})
    todos = TodoList(db, "usr_1", clock, bus)
    yield todos, clock, changes
    db.close()


async def test_views_follow_the_calendar(setup):
    todos, clock, changes = setup
    inbox = await todos.add("Update thumbnail")
    tomorrow = await todos.add("Submit assignment", due=date(2026, 10, 7))
    await todos.add("Pay rent", due=date(2026, 10, 5))  # overdue
    assert [t.title for t in await todos.in_view(View.INBOX)] == ["Update thumbnail"]
    assert [t.title for t in await todos.in_view(View.TODAY)] == ["Pay rent"]
    assert [t.title for t in await todos.in_view(View.UPCOMING)] == ["Submit assignment"]
    clock.advance(24 * 3600)  # next day: "kal" becomes today
    assert {t.title for t in await todos.in_view(View.TODAY)} == {"Pay rent", "Submit assignment"}
    await todos.update(inbox.id, status=Status.WAITING, waiting_on="Rahul")
    await todos.update(tomorrow.id, status=Status.COMPLETED)
    assert [t.title for t in await todos.in_view(View.WAITING)] == ["Update thumbnail"]
    assert [t.title for t in await todos.in_view(View.COMPLETED)] == ["Submit assignment"]
    assert len(await todos.in_view(View.OPEN)) == 2
    assert len(changes) == 5


async def test_find_prefers_substring_and_reports_ambiguity(setup):
    todos, *_ = setup
    await todos.add("Update YouTube thumbnail")
    await todos.add("Update resume")
    assert [t.title for t in await todos.find("thumbnail")] == ["Update YouTube thumbnail"]
    assert len(await todos.find("update")) == 2


async def test_tools_flow(setup):
    todos, *_ = setup
    h = make_harness(*todo_tools(todos))

    async def call(name, args):
        out = await h.executor.execute(ToolCall(name, args))
        return out

    out = await call("tasks_add", {"title": "Thumbnail update karna"})
    assert out.result.ok and out.result.data["task"]["view"] == "inbox"
    out = await call(
        "tasks_update", {"task": "thumbnail", "action": "reschedule", "due": "2026-10-07"}
    )
    assert out.result.ok and out.result.data["task"]["view"] == "upcoming"
    out = await call("tasks_list", {"view": "upcoming"})
    assert out.result.data["tasks"][0]["title"] == "Thumbnail update karna"
    out = await call("tasks_update", {"task": "thumbnail", "action": "complete"})
    assert out.result.data["task"]["status"] == "completed"
    out = await call("tasks_update", {"task": "nothing like this", "action": "complete"})
    assert out.result.error_code == "not_found"
    out = await call("tasks_add", {"title": "x", "due": "kal"})
    assert out.result.error_code == "needs_clarification"


async def test_ambiguous_update_and_delete_requires_click(setup):
    todos, *_ = setup
    await todos.add("Update YouTube thumbnail")
    await todos.add("Update resume")
    h = make_harness(*todo_tools(todos))
    out = await h.executor.execute(
        ToolCall("tasks_update", {"task": "update", "action": "complete"})
    )
    assert isinstance(out, Completed) and out.result.error_code == "ambiguous"
    out = await h.executor.execute(ToolCall("tasks_delete", {"task": "resume"}))
    assert isinstance(out, Deferred)
    pending = h.confirmations.pending()[0]
    assert pending.preview.title == "Delete task “Update resume”"
    assert "voice" not in [o.value for o in pending.allowed_origins]
    h.confirmations.cancel_all("t")
    await out.outcome
