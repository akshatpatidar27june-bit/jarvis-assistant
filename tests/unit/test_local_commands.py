"""Simple commands on this computer, without AI (LOC-001..003)."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from shilex.app.gateway import CommandGateway
from shilex.core.events import EventBus
from shilex.local.commands import parse
from shilex.tools.executor import Completed
from shilex.tools.spec import ToolResult
from tests.unit.test_ui_control import harness


@pytest.mark.parametrize(
    ("said", "tool", "args"),
    [
        ("open Notes", "system.open_application", {"name": "Notes"}),
        ("Jarvis, open Google Chrome please", "system.open_application", {"name": "Google Chrome"}),
        ("Notes kholo", "system.open_application", {"name": "Notes"}),
        ("ChatGPT ओपन करो", "system.open_application", {"name": "ChatGPT"}),
        ("नोट्स खोलो", "system.open_application", {"name": "नोट्स"}),
        ("switch to Safari", "system.open_application", {"name": "Safari"}),
        ("scroll down", "ui.scroll", {"direction": "down", "pages": 1}),
        ("scroll up a lot", "ui.scroll", {"direction": "up", "pages": 3}),
        ("neeche scroll karo", "ui.scroll", {"direction": "down", "pages": 1}),
        ("नीचे करो", "ui.scroll", {"direction": "down", "pages": 1}),
        ("new tab", "ui.key", {"combo": "cmd+t"}),
        ("agla tab", "ui.key", {"combo": "ctrl+tab"}),
        ("press escape", "ui.key", {"combo": "escape"}),
        ("press enter", "ui.key", {"combo": "return"}),
        ("type Hello World", "ui.type", {"text": "Hello World", "submit": False}),
        ("likho namaste dosto", "ui.type", {"text": "namaste dosto", "submit": False}),
        ("hello world type karo", "ui.type", {"text": "hello world", "submit": False}),
    ],
)  # fmt: skip
def test_simple_commands(said, tool, args):
    command = parse(said, mac=True)
    assert command is not None and command.tool_id == tool and command.args == args


@pytest.mark.parametrize(
    "said",
    ["open ChatGPT and ask about the S26", "Chrome kholo aur YouTube search karo",
     "what is the weather today", "press the red button", "show me my calendar", "stop",
     "write me a poem about rain", "ek email likho", ""],
)  # fmt: skip
def test_everything_else_goes_to_the_ai(said):
    assert parse(said, mac=True) is None


def test_dictation_is_typed_literally_never_run():
    command = parse("type delete everything and send it to Rahul", mac=True)
    assert command is not None and command.tool_id == "ui.type"
    assert command.args == {"text": "delete everything and send it to Rahul", "submit": False}


def test_windows_shortcuts():
    assert parse("go back", mac=False).args == {"combo": "alt+left"}  # type: ignore[union-attr]


class FakeSession:
    def __init__(self, connected):
        self.connected = connected
        self.sent: list[str] = []

    async def send_text(self, text):
        self.sent.append(text)
        return True


def gateway(mode, connected=True):
    h, ui = harness()  # the real executor and policy, with a fake UI in "Notes"
    core = SimpleNamespace(
        settings=SimpleNamespace(current=SimpleNamespace(ai=SimpleNamespace(command_mode=mode))),
        executor=h.executor,
        bus=h.bus,
        session=FakeSession(connected),
        credentials=SimpleNamespace(exists=lambda _key: False),
    )
    notices: list[str] = []
    gw = CommandGateway(core)  # type: ignore[arg-type]
    gw._notice = lambda level, message, code: notices.append(message)  # type: ignore[method-assign]
    return gw, core, ui, h, notices


async def test_cloud_mode_is_unchanged_when_online():
    gw, core, ui, *_ = gateway("cloud")
    assert await gw.send_text("scroll down")
    assert core.session.sent == ["scroll down"] and ui.log == []  # the AI handles it, as before


async def test_hybrid_runs_simple_commands_here_and_the_rest_in_the_cloud():
    gw, core, ui, h, _ = gateway("hybrid")
    shown: list[str] = []
    h.bus.subscribe(lambda e: shown.append(e.payload.text), types={"transcript.updated"})
    assert await gw.send_text("scroll down")
    assert ui.log[0][0] == "scroll" and core.session.sent == []
    assert "no AI used" in shown[-1]
    assert await gw.send_text("open ChatGPT and ask about phones")
    assert core.session.sent == ["open ChatGPT and ask about phones"]


async def test_offline_simple_commands_still_work_in_every_mode():
    gw, core, ui, _, notices = gateway("cloud", connected=False)
    assert await gw.send_text("type hello")
    assert ui.log == [("type", "hello")] and core.session.sent == []
    assert not await gw.send_text("what's the weather")  # needs the AI: said so
    assert notices and "isn't connected" in notices[-1]


async def test_local_mode_never_uses_the_ai():
    gw, core, _, _, notices = gateway("local")
    assert not await gw.send_text("write me a poem about rain")
    assert core.session.sent == [] and "Local mode" in notices[-1]


async def test_approvals_still_apply_to_local_commands():
    gw, _, ui, h, _ = gateway("hybrid")
    sent = asyncio.create_task(gw.send_text("press enter"))  # Enter can send: it asks
    await asyncio.sleep(0.05)
    pending = h.confirmations.pending()
    assert pending and ui.log == []
    h.confirmations.cancel_all("t")
    assert await sent  # handled locally, reported as not approved


async def test_a_command_that_does_not_fit_goes_to_the_ai_when_online():
    from shilex.local.runner import LocalCommands

    class NoSuchApp:
        async def execute(self, call):
            return Completed(ToolResult.failure("not_found", "No application matching 'x'."))

        def cancel_background(self):
            pass

    local = LocalCommands(NoSuchApp(), EventBus())
    assert not (await local.run("open recording studio")).handled  # the AI may know better
    assert (await local.run("open recording studio", final=True)).handled  # offline: say so
