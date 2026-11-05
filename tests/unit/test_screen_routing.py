"""Screen goals go to computer_task (decided by the app, not the prompt); a spoken stop stops."""

from __future__ import annotations

import asyncio

import pytest

from shilex.agent.intent import is_screen_task, is_stop
from shilex.agent.routing import ScreenRouter
from shilex.ai.events import TranscriptUpdated, UserNotice
from shilex.core.events import EventBus
from shilex.tools.executor import Completed, ToolCall
from shilex.tools.spec import ToolResult
from tests.unit.test_computer_agent import setup


@pytest.mark.parametrize(
    "text",
    ["stop", "Jarvis stop", "stop everything", "Jarvis ruk jao", "ruko", "बस बंद करो",
     "रुक जाओ", "cancel it now", "bas karo", "stop it please"],
)  # fmt: skip
def test_stop_phrases(text):
    assert is_stop(text)


@pytest.mark.parametrize(
    "text",
    ["stop the music", "don't stop until you find the chat", "what is a bus stop",
     "open Chrome", "band baja do", ""],
)  # fmt: skip
def test_not_a_stop(text):
    assert not is_stop(text)


def test_stop_needs_the_name_while_music_plays():
    assert not is_stop("stop", need_name=True)  # could be a lyric
    assert is_stop("Jarvis stop", need_name=True)


@pytest.mark.parametrize(
    "text",
    ["Open ChatGPT and find my chat about Recordly",
     "Click the second option and scroll down",
     "Open Chrome, search the topic and then summarize it",
     "ChatGPT kholo aur Recordly wali chat dhundo",
     "Claude mein purani conversation dhundo",
     "Find my previous conversation about Recordly",
     "ChatGPT ओपन करो और पूछो S26 लेना चाहिए?",
     "Open ChatGPT and ask whether to buy the S26"],
)  # fmt: skip
def test_screen_tasks(text):
    assert is_screen_task(text)


@pytest.mark.parametrize(
    "text", ["Open Chrome", "Click the Save button", "What time is it?", "Volume kam karo", "stop"]
)
def test_single_steps_stay_direct(text):
    assert not is_screen_task(text)


class FakeExecutor:
    def __init__(self, gate: asyncio.Event | None = None, result: ToolResult | None = None):
        self.calls: list[ToolCall] = []
        self.gate = gate
        self.result = result or ToolResult.success("ok")

    async def execute(self, call):
        self.calls.append(call)
        if self.gate is not None and call.name == "computer_task":
            await self.gate.wait()
        return Completed(self.result)

    def cancel_background(self):
        pass


class FakeSession:
    def __init__(self):
        self.interrupted = 0
        self.notices: list[str] = []
        self.running: list[asyncio.Task] = []

    async def interrupt(self):
        self.interrupted += 1
        for task in self.running:
            task.cancel()

    async def notify_model(self, notice):
        self.notices.append(notice)


def rig(executor=None, need_name=lambda: False):
    bus, cancelled = EventBus(), []
    executor = executor or FakeExecutor()
    router = ScreenRouter(executor, bus, cancelled.append, need_name)  # type: ignore[arg-type]
    session = FakeSession()
    router.session = session
    return router, bus, executor, session, cancelled


def say(bus, text, turn="t1", final=True):
    bus.publish(TranscriptUpdated(role="user", turn_id=turn, text=text, final=final))


async def test_a_single_screen_step_for_a_screen_goal_becomes_computer_task():
    router, bus, executor, *_ = rig()
    say(bus, "Open ChatGPT and find my chat about Recordly")
    await router.execute(ToolCall("ui_inspect", {}, call_id="c1"))
    await router._job
    call = executor.calls[0]
    assert call.name == "computer_task" and call.call_id == "c1"
    assert call.args["goal"] == "Open ChatGPT and find my chat about Recordly"


async def test_simple_requests_and_other_tools_are_untouched():
    router, bus, executor, *_ = rig()
    say(bus, "Open Chrome")
    await router.execute(ToolCall("open_application", {"name": "Chrome"}))
    say(bus, "Open WhatsApp and send hi to Rahul", turn="t2")
    await router.execute(ToolCall("whatsapp_send", {"to": "Rahul", "text": "hi"}))
    assert [c.name for c in executor.calls] == ["open_application", "whatsapp_send"]


async def test_the_task_runs_in_the_background_and_speaking_again_cant_kill_it():
    gate = asyncio.Event()
    router, bus, executor, session, _ = rig(FakeExecutor(gate))
    say(bus, "Open ChatGPT and find my chat about Recordly")
    started = await router.execute(ToolCall("ui_inspect", {}))
    assert started.result.data["status"] == "started"  # the model can say "on it" now
    assert router.working  # keeps the mic on so a spoken stop is heard
    busy = await router.execute(ToolCall("ui_click", {"target": "Send"}))
    again = await router.execute(ToolCall("computer_task", {"goal": "the same thing"}))
    assert busy.result.error_code == "busy" and again.result.error_code == "busy"
    gate.set()
    await router._job
    assert not router.working and [c.name for c in executor.calls] == ["computer_task"]
    assert session.notices[-1].startswith("[App notice] Screen task result: ok")


async def test_spoken_stop_cancels_at_once_and_blocks_until_a_new_request():
    gate = asyncio.Event()
    router, bus, executor, session, cancelled = rig(FakeExecutor(gate))
    notices: list[str] = []
    bus.subscribe(lambda e: notices.append(e.payload.message), types={UserNotice.event_type})
    say(bus, "Open ChatGPT and find my chat about Recordly")
    await router.execute(ToolCall("ui_inspect", {}))
    job = router._job
    await asyncio.sleep(0)

    say(bus, "Jarvis ruk", turn="t2", final=False)  # the first words heard are enough
    assert cancelled == ["Stopped by voice"] and notices == ["Stopped."]
    await asyncio.sleep(0)
    assert job is not None and job.done() and not router.working
    assert session.interrupted == 1 and "don't resume" in session.notices[-1]
    assert not any("Screen task result" in n for n in session.notices)  # no late result
    late = await router.execute(ToolCall("ui_click", {"target": "Send"}))
    assert late.result.error_code == "stopped"  # a late call from the model can't resume

    say(bus, "Jarvis ruk jao", turn="t2")  # the same stop, finished: nothing new
    assert session.interrupted == 1
    say(bus, "Open Notes", turn="t3")
    allowed = await router.execute(ToolCall("open_application", {"name": "Notes"}))
    assert allowed.result.ok


async def test_the_stop_button_also_stops_the_background_task():
    router, bus, *_ = rig(FakeExecutor(asyncio.Event()))
    say(bus, "Open ChatGPT and find my chat about Recordly")
    await router.execute(ToolCall("ui_inspect", {}))
    await asyncio.sleep(0)
    router.cancel_background()  # what session.interrupt() calls
    await asyncio.sleep(0)
    assert not router.working


async def test_stop_while_music_plays_needs_the_name():
    router, bus, _, _, cancelled = rig(need_name=lambda: True)
    say(bus, "stop", final=False)
    assert cancelled == []
    say(bus, "Jarvis stop", turn="t2", final=False)
    assert cancelled == ["Stopped by voice"]


async def test_an_answer_to_the_agents_question_continues_the_same_goal():
    needs_user = ToolResult.success("NEED THE USER: which chat?", status="needs_user")
    router, bus, executor, *_ = rig(FakeExecutor(result=needs_user))
    say(bus, "Open ChatGPT and find my chat about Recordly")
    await router.execute(ToolCall("ui_inspect", {}))
    await router._job
    assert "NEED THE USER" in router.session.notices[-1]
    say(bus, "the newest one", turn="t2")
    await router.execute(ToolCall("ui_click", {"target": "Recordly"}))
    await router._job
    again = executor.calls[1]
    assert again.name == "computer_task"
    assert again.args["goal"] == "Open ChatGPT and find my chat about Recordly"
    assert again.args["context"] == "the newest one"


async def test_routed_task_runs_the_real_agent_loop_through_approved_tools():
    """Simulated end to end: the model only inspects; the app runs the whole task."""
    h, ui, planner, _ = setup([
        '{"thought":"open it","action":"click","target":"Recordly launch plan"}',
        '{"thought":"open","action":"done","summary":"The Recordly launch plan chat is open."}',
    ])  # fmt: skip
    router = ScreenRouter(h.executor, h.bus, h.tasks.cancel_all)
    session = router.session = FakeSession()
    say(h.bus, "Open ChatGPT and find my chat about Recordly")
    started = await router.execute(ToolCall("ui_inspect", {}))
    assert started.result.data["status"] == "started"
    await asyncio.wait_for(router._job, 10)
    assert "Recordly launch plan chat is open" in session.notices[-1]
    assert ui.current == "chat" and len(planner.prompts) == 2


async def test_no_step_by_step_commentary_only_approvals_and_the_result():
    h, ui, _, _ = setup([
        '{"thought":"open it","action":"click","target":"Recordly launch plan"}',
        '{"thought":"type","action":"type","text":"hello","target":"Message ChatGPT"}',
        '{"thought":"open","action":"done","summary":"Typed hello in the Recordly chat."}',
    ])  # fmt: skip
    router = ScreenRouter(h.executor, h.bus, h.tasks.cancel_all)
    session = router.session = FakeSession()
    say(h.bus, "Open ChatGPT, find my Recordly chat and type hello")
    await router.execute(ToolCall("ui_inspect", {}))
    await asyncio.wait_for(router._job, 10)
    assert len(session.notices) == 1 and "Screen task result" in session.notices[0]


async def test_an_approval_inside_the_task_is_said_out_loud():
    """The real run: Enter needed approval, nobody said so, and it expired unseen."""
    from datetime import UTC, datetime

    from shilex.safety.confirmation import (
        ConfirmationPreview,
        ConfirmationRequested,
        ConfirmationSnapshot,
        ConfirmationState,
        PreviewField,
    )
    from shilex.safety.risk import OriginKind, RiskLevel

    router, bus, _, session, _ = rig(FakeExecutor(asyncio.Event()))
    say(bus, "Open ChatGPT and ask whether to buy the S26")
    await router.execute(ToolCall("ui_inspect", {}))
    now = datetime.now(UTC)
    request = ConfirmationSnapshot(
        id="c1", task_id=None, tool_id="ui.key", risk=RiskLevel.EXTERNAL_COMMS,
        preview=ConfirmationPreview(
            title="Press Enter in ChatGPT", fields=(PreviewField(label="App", value="ChatGPT"),)
        ),
        state=ConfirmationState.PENDING, allowed_origins=(OriginKind.DESKTOP, OriginKind.VOICE),
        created_at=now, expires_at=now,
    )  # fmt: skip
    bus.publish(ConfirmationRequested(request=request))
    await asyncio.gather(*router._notes)
    notice = session.notices[-1]
    assert "waiting for the user's approval" in notice and "Press Enter in ChatGPT" in notice
    assert "say yes or no" in notice
    router.cancel_background()


def test_everyday_hindi_commands_stay_direct():
    assert not is_screen_task("लाइट बंद करो और म्यूजिक चलाओ")  # no screen work in it
    assert not is_screen_task("ChatGPT ओपन करो")  # one step


def test_sites_with_desktop_apps_open_the_app():
    from shilex.agent.computer import app_for_url

    assert app_for_url("https://chatgpt.com/") == "ChatGPT"
    assert app_for_url("www.claude.ai/new") == "Claude"
    assert app_for_url("https://wikipedia.org") is None


async def test_click_only_approvals_say_so():
    from shilex.tools.executor import Deferred

    async def never():
        await asyncio.sleep(10)

    task = asyncio.ensure_future(never())
    click = Deferred("c1", "Delete file", task, voice_ok=False)  # type: ignore[arg-type]
    assert "CLICKING" in click.interim_result().message
    assert "saying yes" in Deferred("c2", "Send", task).interim_result().message  # type: ignore[arg-type]
    task.cancel()


async def test_the_agent_opens_the_installed_app_instead_of_its_website():
    from shilex.agent.computer import ComputerAgent
    from shilex.agent.planner import Step

    calls: list[ToolCall] = []

    async def run_tool(_ctx, call):
        calls.append(call)
        return ToolResult.success("ok") if installed else ToolResult.failure("not_found", "no")

    agent = ComputerAgent(None, None)
    agent._run_tool = run_tool  # type: ignore[method-assign]
    step = Step("open_url", {"url": "https://chatgpt.com"}, "open it")
    installed = True
    await agent._act(None, step)  # type: ignore[arg-type]
    assert [c.name for c in calls] == ["open_application"] and calls[0].args == {"name": "ChatGPT"}
    calls.clear()
    installed = False  # not installed: the website after all
    await agent._act(None, step)  # type: ignore[arg-type]
    assert [c.name for c in calls] == ["open_application", "open_url"]
