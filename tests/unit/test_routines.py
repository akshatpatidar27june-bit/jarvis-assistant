from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock
from zoneinfo import ZoneInfo

import httpx
import pytest

from shilex.app.gateway import CommandGateway
from shilex.core.clock import FakeClock
from shilex.core.events import EventBus
from shilex.personal.routine_tools import routine_tools
from shilex.personal.routines import RoutineStore
from shilex.storage.database import Database
from shilex.storage.repositories import MetaStore
from shilex.tools.builtin.weather import weather_tool
from shilex.tools.executor import Completed, ToolCall
from tests.fakes.tools import make_harness


@pytest.fixture
async def store(tmp_path):
    db = Database(tmp_path / "r.db")
    db.open()
    clock = FakeClock(datetime(2026, 10, 12, 8, 0, tzinfo=ZoneInfo("Asia/Kolkata")))
    yield RoutineStore(db, "usr_1", clock, EventBus()), MetaStore(db)
    db.close()


async def run(h, name, args):
    out = await h.executor.execute(ToolCall(name, args))
    assert isinstance(out, Completed)
    return out.result


async def test_examples_are_created_once_and_never_come_back(store):
    routines, meta = store
    await routines.seed_defaults(meta)
    names = [r.name for r in await routines.all()]
    assert names == ["End of day", "Focus mode", "Good morning"]
    morning = await routines.find("good morning")
    await routines.delete(morning.id)
    await routines.seed_defaults(meta)  # e.g. next app start
    assert [r.name for r in await routines.all()] == ["End of day", "Focus mode"]


async def test_run_by_phrase_returns_the_steps(store):
    routines, meta = store
    await routines.seed_defaults(meta)
    h = make_harness(*routine_tools(routines))
    result = await run(h, "routine_run", {"name": "subah ki briefing"})
    assert result.ok and "Good morning" in result.message
    assert any("daily briefing" in step.lower() for step in result.data["steps"])
    missing = await run(h, "routine_run", {"name": "party mode"})
    assert not missing.ok and "Focus mode" in missing.message


async def test_reviewed_plan_is_sent_once_without_changing_the_saved_routine(store):
    routines, _ = store
    saved = await routines.save("Focus", ["First", "Skip me", "Last"])
    send = AsyncMock(return_value=True)
    core = SimpleNamespace(
        routines=routines,
        options=SimpleNamespace(provider="gemini"),
        settings=SimpleNamespace(
            current=SimpleNamespace(ai=SimpleNamespace(command_mode="hybrid"))
        ),
        session=SimpleNamespace(connected=True, send_text=send),
    )
    gateway = CommandGateway(core)
    assert await gateway.run_rehearsal(saved.id, [])
    assert await gateway.run_rehearsal("missing", ["First"])
    core.options.provider = "scripted"
    assert "Demo mode" in await gateway.run_rehearsal(saved.id, ["First"])
    send.assert_not_called()

    core.options.provider = "gemini"
    assert await gateway.run_rehearsal(saved.id, ["  Last ", "Revised first step"]) == ""
    send.assert_called_once()
    (prompt,) = send.call_args.args
    assert prompt.endswith("\n\n1. Last\n2. Revised first step")
    assert "approval prompts" in prompt
    assert "Skip me" not in prompt
    assert await routines.all() == [saved]


async def test_create_and_change_a_routine_by_voice(store):
    routines, _ = store
    h = make_harness(*routine_tools(routines))
    saved = await run(
        h, "routine_save",
        {"name": "Gym mode", "steps": ["Play my workout playlist", "Set volume to 70%"],
         "phrases": ["gym mode", "workout shuru"]},
    )  # fmt: skip
    assert saved.ok and "“gym mode”" in saved.message
    await run(h, "routine_save", {"name": "Gym mode", "steps": ["Set volume to 80%"]})
    gym = await routines.find("gym mode")
    assert gym.steps == ("Set volume to 80%",) and len(await routines.all()) == 1
    assert "Gym mode" in routines.brief_sync()


async def test_weather_uses_the_users_city():
    def handler(request: httpx.Request) -> httpx.Response:
        if "geocoding" in str(request.url):
            assert request.url.params["name"] == "Ahmedabad"
            return httpx.Response(200, json={"results": [{"name": "Ahmedabad", "latitude": 23.0,
                                                          "longitude": 72.6}]})  # fmt: skip
        return httpx.Response(200, json={
            "current": {"temperature_2m": 31.2, "weather_code": 2},
            "daily": {"temperature_2m_max": [34.0], "temperature_2m_min": [24.5],
                      "precipitation_probability_max": [20]},
        })  # fmt: skip

    http = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    h = make_harness(weather_tool(lambda: "Ahmedabad", http))
    result = await run(h, "get_weather", {})
    assert result.ok and "31.2°C" in result.message and "partly cloudy" in result.message
    assert "20% chance of rain" in result.message
    nowhere = make_harness(weather_tool(lambda: "", http))
    asked = await run(nowhere, "get_weather", {})
    assert not asked.ok and "Which city" in asked.message
