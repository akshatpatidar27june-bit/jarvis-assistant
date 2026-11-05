import asyncio

from shilex.config.schema import AppSettings
from shilex.core.events import EventBus
from shilex.safety.risk import OriginKind
from shilex.tools.builtin.app_control import app_tools
from shilex.tools.executor import Completed, Deferred, ToolCall
from tests.fakes.tools import make_harness


def harness():
    bus = EventBus()
    state = {"settings": AppSettings()}
    state["settings"].features.contacts = False

    def update(mutate):
        mutate(state["settings"])

    h = make_harness(*app_tools(bus, lambda: state["settings"], update))
    return h, bus, state


async def test_open_page_asks_the_ui_to_show_it():
    h, bus, _ = harness()
    shown = []
    bus.subscribe(
        lambda e: shown.append((e.payload.page, e.payload.section)), types={"ui.navigate"}
    )
    out = await h.executor.execute(
        ToolCall("app_open_page", {"page": "settings", "section": "phone remote"})
    )
    assert isinstance(out, Completed) and out.result.ok
    assert shown == [(5, "Phone remote")]


async def test_turning_a_feature_on_needs_approval_off_does_not():
    # 2026-10-11 14:59: "contacts turn on kar do" opened macOS System Settings instead.
    h, _, state = harness()
    desktop = h.confirmations.mint_resolver(OriginKind.DESKTOP)
    out = await h.executor.execute(
        ToolCall("app_switch_feature", {"feature": "contacts", "on": True})
    )
    assert isinstance(out, Deferred) and state["settings"].features.contacts is False
    request = h.confirmations.pending()[0]
    assert request.preview.title == "Turn on Contacts"
    assert OriginKind.VOICE in request.allowed_origins
    assert desktop.approve(out.confirmation_id).ok
    assert (await asyncio.wait_for(out.outcome, 2)).ok
    assert state["settings"].features.contacts is True

    out = await h.executor.execute(
        ToolCall("app_switch_feature", {"feature": "gmail", "on": False})
    )
    assert isinstance(out, Completed) and out.result.ok  # off: no approval
    assert state["settings"].features.gmail is False


def test_assistant_knows_its_own_app():
    from shilex.ai.instructions import build_instructions

    text = build_instructions(AppSettings(), "macOS")
    assert "up to 5" in text and "send_feedback" in text and "app_open_page" in text
