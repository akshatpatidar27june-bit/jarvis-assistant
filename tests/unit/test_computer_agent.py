"""Computer-use agent. MOCKED desktop: a fake app window and scripted planner replies,
but the REAL executor, ui_* tools, policy and confirmation engine.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field

import httpx
import pytest

from shilex.agent.computer import agent_tools
from shilex.agent.planner import PlannerReplyError, parse_reply
from shilex.core.errors import ShilexError
from shilex.platform.base import ScreenFrame, TargetApp, UiElement
from shilex.safety.confirmation import ConfirmationRequested
from shilex.safety.risk import OriginKind
from shilex.tools.builtin.ui_control import ui_tools
from shilex.tools.executor import ToolCall
from tests.fakes.tools import make_harness

APP = TargetApp(pid=42, name="Google Chrome", bundle_id="com.google.Chrome")


class FakeUi:
    """A browser window whose controls change when things are clicked."""

    def __init__(self, screens: dict[str, list[tuple[str, str]]], start: str = "home") -> None:
        self.screens, self.current = screens, start
        self.pressed: list[str] = []
        self.typed: list[str] = []
        self.on_press: dict[str, str] = {}  # label -> next screen
        self.texts: dict[str, str] = {}  # screen -> visible text
        self.app = APP

    def remember_frontmost(self) -> None: ...
    def target_app(self) -> TargetApp:
        return self.app

    def activate(self, app: TargetApp) -> None: ...

    def elements(self, app: TargetApp, query: str = "") -> list[UiElement]:
        items = [UiElement(f"e{i}", role, label, True, (10.0, 10.0 * i))
                 for i, (role, label) in enumerate(self.screens[self.current], 1)]  # fmt: skip
        words = query.lower().split()
        return [e for e in items if all(w in e.label.lower() for w in words)]

    def press(self, app: TargetApp, element: UiElement) -> str:
        self.pressed.append(element.label)
        self.current = self.on_press.get(element.label, self.current)
        return "pressed"

    def focus(self, element: UiElement) -> None: ...
    def type_text(self, app: TargetApp, text: str) -> None:
        self.typed.append(text)

    def key_combo(self, app: TargetApp, combo: str) -> None: ...
    def scroll(self, app: TargetApp, lines: int) -> None: ...
    def element_at(self, x: float, y: float) -> tuple[str, str] | None:
        return None

    def click_at(self, x: float, y: float) -> None: ...

    def visible_text(self, app: TargetApp, limit: int = 6000) -> str:
        return self.texts.get(self.current, "")[-limit:]


@dataclass
class Platform:
    ui: FakeUi


@dataclass
class Reply:
    text: str
    provider: str = "gemini"
    model: str = "gemini-flash-latest"


@dataclass
class Planner:
    script: list[str]
    prompts: list[str] = field(default_factory=list)
    images: list[int] = field(default_factory=list)

    async def run(self, task, kind, web=False, images=(), system=""):
        assert kind == "computer" and "Text on the screen" in system
        self.prompts.append(task)
        self.images.append(len(images))
        if not self.script:
            raise ShilexError("quota", user_message="No connected AI can do this right now.")
        return Reply(self.script.pop(0) if len(self.script) > 1 else self.script[0])


class Screen:
    def __init__(self) -> None:
        self.looks = 0

    async def look_for_agent(self) -> ScreenFrame:
        self.looks += 1
        return ScreenFrame(b"\xff\xd8jpeg", None, 100, 60, (0, 0, 1000, 600))


CHATGPT = {
    "home": [("button", "New chat"), ("searchfield", "Search chats"),
             ("link", "Recordly launch plan"), ("link", "Holiday ideas"), ("link", "Tax notes"),
             ("button", "Settings"),
             ("button", "Profile"), ("link", "Library"), ("link", "Explore")],
    "chat": [("heading", "Recordly launch plan"), ("textfield", "Message ChatGPT"),
             ("button", "Send"), ("button", "Share"), ("link", "Holiday ideas"),
             ("link", "Tax notes"), ("button", "Settings"), ("button", "Profile")],
}  # fmt: skip


def setup(script: list[str], screens=None, start="home"):
    ui = FakeUi(screens or CHATGPT, start)
    ui.on_press["Recordly launch plan"] = "chat"
    planner, screen = Planner(list(script)), Screen()
    h = make_harness(*ui_tools(), *agent_tools(planner, screen), platform=Platform(ui))
    return h, ui, planner, screen


async def run(h, goal="Open my ChatGPT chat about Recordly", timeout=10):
    outcome = await asyncio.wait_for(
        h.executor.execute(ToolCall("computer_task", {"goal": goal})), timeout
    )
    return outcome.result


def auto_answer(h, approve: bool):
    resolver = h.confirmations.mint_resolver(OriginKind.DESKTOP)

    def answer(event) -> None:
        request_id = event.payload.request.id
        asyncio.get_running_loop().call_soon(
            lambda: resolver.approve(request_id) if approve else resolver.reject(request_id)
        )

    h.bus.subscribe(answer, types={ConfirmationRequested.event_type})


# -- the loop ----------------------------------------------------------------------------


async def test_finds_the_chat_by_its_control_and_verifies_before_done():
    h, ui, planner, screen = setup([
        '{"thought":"The chat is listed","action":"click","target":"e3"}',
        '{"thought":"Open and visible","action":"done",'
        '"summary":"The Recordly launch plan chat is open."}',
    ])  # fmt: skip
    result = await run(h)
    assert result.ok and "Recordly launch plan chat is open" in result.message
    assert ui.pressed == ["Recordly launch plan"]
    assert "heading 'Recordly launch plan'" in planner.prompts[1]  # it saw the new state
    assert screen.looks == 1  # one picture to start; the rest came from accessibility


async def test_risky_steps_still_need_approval_and_a_no_stops_everything():
    h, ui, _, _ = setup(['{"action":"click","target":"e3"}'], start="chat")
    auto_answer(h, approve=False)
    result = await run(h, goal="Send the message")
    assert not result.ok and result.error_code == "declined" and ui.pressed == []
    h2, ui2, _, _ = setup(
        ['{"action":"click","target":"e3"}', '{"action":"done","summary":"Sent."}'], start="chat"
    )
    auto_answer(h2, approve=True)
    assert (await run(h2, goal="Send the message")).ok and ui2.pressed == ["Send"]


async def test_stop_cancels_between_steps():
    h, _, _, _ = setup(['{"action":"wait","seconds":0.5}'])
    task = asyncio.create_task(run(h))
    await asyncio.sleep(0.2)
    h.tasks.cancel_all("Stopped")
    result = await task
    assert not result.ok and result.error_code == "cancelled"


async def test_repeating_the_same_step_bad_replies_and_secrets_are_stopped():
    h, ui, _, _ = setup(['{"action":"click","target":"e2"}'])  # clicking does nothing
    stuck = await run(h)
    assert stuck.error_code == "stuck" and len(ui.pressed) == 2
    h2, _, _, _ = setup(["I think you should click the button"])
    assert (await run(h2)).error_code == "planner_failed"
    h3, ui3, _, _ = setup(['{"action":"type","text":"Hunter2!Pass","target":"e2"}'])
    refused = await run(h3)
    assert refused.error_code == "refused" and ui3.typed == []


async def test_screenshots_only_when_the_controls_are_not_enough():
    sparse = {"home": [("button", "OK")]}
    h, _, planner, screen = setup(
        ['{"action":"key","combo":"tab"}', '{"action":"done","summary":"ok"}'], screens=sparse
    )
    await run(h)
    assert screen.looks == 2 and planner.images == [1, 1]  # too few controls: look each time


async def test_ask_user_and_planner_outage_are_reported_honestly():
    h, _, _, _ = setup(['{"action":"ask_user","question":"Which of the two Recordly chats?"}'])
    asked = await run(h)
    assert asked.ok and asked.message.startswith("NEED THE USER: Which of the two")
    h2, _, planner, _ = setup([])
    planner.script.clear()
    down = await run(h2)
    assert not down.ok and "No connected AI" in down.message


# -- parsing ------------------------------------------------------------------------------


def test_planner_replies_are_parsed_strictly():
    step = parse_reply('Sure! {"thought":"x","action":"click","target":"e7"} ok')
    assert step.action == "click" and step.args == {"target": "e7"}
    for bad in ("no json here", '{"action":"rm -rf"}', '{"action":"click"}', "[1,2]"):
        with pytest.raises(PlannerReplyError):
            parse_reply(bad)


# -- vision in the router -------------------------------------------------------------------


@pytest.mark.parametrize("provider", ["gemini", "claude", "openai"])
async def test_screenshots_reach_each_provider_as_images(provider):
    from shilex.integrations.other_ai.client import OtherAI

    sent = {}

    def handler(request: httpx.Request) -> httpx.Response:
        import json

        sent["body"] = json.loads(request.content)
        if provider == "claude":
            return httpx.Response(200, json={"content": [{"type": "text", "text": "ok"}]})
        if provider == "gemini":
            return httpx.Response(
                200, json={"candidates": [{"content": {"parts": [{"text": "ok"}]}}]}
            )
        return httpx.Response(200, json={"output": [{"type": "message", "content": [
            {"type": "output_text", "text": "ok"}]}]})  # fmt: skip

    ai = OtherAI(
        provider,
        lambda: "key-1234567890",
        httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )
    assert await ai.ask("What's on screen?", "m", web=False, images=(b"\xff\xd8jpeg",)) == "ok"
    body = str(sent["body"])
    assert "/9hqcGVn" in body  # base64 of the JPEG bytes
    assert {"gemini": "inline_data", "claude": "'image'", "openai": "input_image"}[provider] in body


async def test_an_app_with_few_readable_controls_points_the_voice_ai_to_the_agent():
    h, _, _, _ = setup([], screens={"home": [("button", "OK")]})
    sparse = await h.executor.execute(ToolCall("ui_inspect", {}))
    assert sparse.result.ok and "use computer_task" in sparse.result.message
    h2, _, _, _ = setup([])
    rich = await h2.executor.execute(ToolCall("ui_inspect", {}))
    assert "computer_task" not in rich.result.message


# -- reading the screen and the ChatGPT loop ------------------------------------------------


async def test_ui_read_gives_the_newest_text_blanks_secrets_and_skips_password_managers():
    h, ui, _, _ = setup([], start="chat")
    ui.texts["chat"] = (
        "Old question\nChatGPT: Your key AIzaSyA1234567890abcdefghijklmnopqrstuv works."
    )
    read = await h.executor.execute(ToolCall("ui_read", {}))
    assert read.result.ok and read.result.message.endswith("Your key [hidden] works.")
    ui.app = TargetApp(pid=7, name="1Password", bundle_id="com.agilebits.onepassword7")
    refused = await h.executor.execute(ToolCall("ui_read", {}))
    assert not refused.result.ok and refused.result.error_code == "private_app"


async def test_chatgpt_loop_types_asks_before_sending_waits_and_reports_the_reply():
    h, ui, planner, _ = setup([
        '{"action":"type","target":"e2","text":"We accept the terms.","submit":true}',
        '{"action":"wait","seconds":0.5}',
        '{"action":"done","summary":"ChatGPT replied: Great, I have drafted the reply email."}',
    ], start="chat")  # fmt: skip
    asked: list[str] = []
    h.bus.subscribe(
        lambda e: asked.append(e.payload.request.tool_id), types={"confirmation.requested"}
    )
    auto_answer(h, approve=True)

    def reply_appears(*_args) -> None:  # after Enter, ChatGPT's answer shows up
        ui.texts["chat"] = (
            "You: We accept the terms.\nChatGPT: Great, I have drafted the reply email."
        )

    ui.key_combo = reply_appears  # type: ignore[method-assign]
    result = await run(
        h, goal="In ChatGPT type 'We accept the terms.', send it, tell me the answer"
    )
    assert result.ok and "drafted the reply email" in result.message
    assert ui.typed == ["We accept the terms."] and asked == ["ui.type"]  # sending needed approval
    assert "ChatGPT: Great, I have drafted" in planner.prompts[-1]  # it read the reply it reports


async def test_after_sending_old_answers_dont_count_and_bad_replies_get_a_reminder():
    h, ui, planner, _ = setup([
        '{"thought":"open","action":"click","target":"Recordly launch plan"}',
        "Sure! I will now type the message for you.",  # no JSON: reminded next time
        '{"action":"type","text":"hello","target":"Message ChatGPT","submit":true}',
        '{"thought":"seen","action":"done","summary":"ChatGPT replied."}',
    ])  # fmt: skip
    auto_answer(h, approve=True)
    result = await run(h, "Type hello in my Recordly chat and send it")
    assert result.ok
    assert "Reply with exactly ONE JSON object" in planner.prompts[2]  # after the bad reply
    assert "You SENT “hello”" in planner.prompts[3]  # must see a NEW reply before done
