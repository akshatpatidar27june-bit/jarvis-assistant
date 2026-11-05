import asyncio

from shilex.platform.base import TargetApp, UiElement
from shilex.safety.risk import OriginKind, RiskLevel
from shilex.tools.builtin.ui_control import ui_tools
from shilex.tools.builtin.ui_targets import key_risk, label_risk
from shilex.tools.executor import Completed, Deferred, ToolCall
from tests.fakes.platform import fake_platform
from tests.fakes.tools import make_harness

APP = TargetApp(pid=42, name="Notes", bundle_id="com.apple.Notes")


def el(ref, role, label, enabled=True):
    return UiElement(ref=ref, role=role, label=label, enabled=enabled, center=(10, 10))


class FakeUi:
    def __init__(self):
        self.window = [
            el("e1", "button", "Settings"),
            el("e2", "button", "Send"),
            el("e3", "button", "Delete note"),
            el("e4", "button", "Save"),
            el("e5", "button", "Save As…"),
            el("e6", "textfield", "Search"),
            el("e7", "button", "Buy now"),
            el("e8", "button", "Disabled", enabled=False),
        ]
        self.log = []
        self.app = APP

    def remember_frontmost(self):
        pass

    def target_app(self):
        return self.app

    def activate(self, app):
        pass

    def elements(self, app, query=""):
        return list(self.window)

    def press(self, app, element):
        self.log.append(("press", element.label))
        return "pressed"

    def focus(self, element):
        self.log.append(("focus", element.label))

    def type_text(self, app, text):
        self.log.append(("type", text))

    def key_combo(self, app, combo):
        self.log.append(("key", combo))

    def scroll(self, app, lines):
        self.log.append(("scroll", lines))


def harness():
    services, _ = fake_platform()
    ui = FakeUi()
    object.__setattr__(services, "ui", ui)
    h = make_harness(*ui_tools(), platform=services)
    return h, ui


async def call(h, name, args):
    return await h.executor.execute(ToolCall(name, args))


def test_risk_classification():
    assert label_risk("Settings") is RiskLevel.LOCAL_CHANGE
    assert label_risk("Send message") is RiskLevel.EXTERNAL_COMMS
    assert label_risk("Move to Trash") is RiskLevel.DESTRUCTIVE
    assert label_risk("Place order") is RiskLevel.FINANCIAL
    assert key_risk("cmd+q") is RiskLevel.DESTRUCTIVE
    assert key_risk("return") is RiskLevel.EXTERNAL_COMMS
    assert key_risk("cmd+t") is RiskLevel.LOCAL_CHANGE


async def test_inspect_and_safe_click_by_ref_runs_immediately():
    h, ui = harness()
    out = await call(h, "ui_inspect", {})
    refs = {e["label"]: e["ref"] for e in out.result.data["elements"]}
    out = await call(h, "ui_click", {"target": refs["Settings"]})
    assert isinstance(out, Completed) and out.result.ok
    assert ui.log == [("press", "Settings")]


async def test_risky_clicks_need_approval_with_the_right_channels():
    h, ui = harness()
    voice = h.confirmations.mint_resolver(OriginKind.VOICE)
    desktop = h.confirmations.mint_resolver(OriginKind.DESKTOP)
    out = await call(h, "ui_click", {"target": "send"})
    assert isinstance(out, Deferred) and ui.log == []
    assert h.confirmations.pending()[0].preview.title == "Click “Send” in Notes"
    assert voice.approve(out.confirmation_id).ok
    assert (await asyncio.wait_for(out.outcome, 2)).ok and ui.log == [("press", "Send")]

    out = await call(h, "ui_click", {"target": "Delete note"})
    assert not voice.approve(out.confirmation_id).ok  # destructive: click only
    desktop.reject(out.confirmation_id)
    await out.outcome
    out = await call(h, "ui_click", {"target": "Buy now"})
    pending = h.confirmations.pending()[0]
    assert pending.risk is RiskLevel.FINANCIAL and "voice" not in pending.allowed_origins
    h.confirmations.cancel_all("t")
    await out.outcome
    assert ui.log == [("press", "Send")]


async def test_vague_targets_ask_and_disabled_are_ignored():
    h, ui = harness()
    out = await call(h, "ui_click", {"target": "sav"})
    assert out.result.error_code == "ambiguous" and len(out.result.data["candidates"]) == 2
    out = await call(h, "ui_click", {"target": "Save"})  # exact label wins over "Save As…"
    assert out.result.ok and ui.log[-1] == ("press", "Save")
    out = await call(h, "ui_click", {"target": "Disabled"})
    assert out.result.error_code == "not_found"


async def test_typing_and_submit_and_keys():
    h, ui = harness()
    out = await call(h, "ui_type", {"text": "react tutorial", "target": "Search"})
    assert out.result.ok and ui.log == [("focus", "Search"), ("type", "react tutorial")]
    out = await call(h, "ui_type", {"text": "hi", "submit": True})
    assert isinstance(out, Deferred)  # Enter can send/submit
    h.confirmations.cancel_all("t")
    await out.outcome
    out = await call(h, "ui_type", {"text": "x", "target": "Settings"})
    assert out.result.error_code == "needs_clarification"
    assert (await call(h, "ui_key", {"combo": "cmd+t"})).result.ok
    assert isinstance(await call(h, "ui_key", {"combo": "cmd+q"}), Deferred)
    h.confirmations.cancel_all("t")
    assert (
        await call(h, "ui_key", {"combo": "cmd+banana"})
    ).result.error_code == "needs_clarification"
    assert (await call(h, "ui_scroll", {"direction": "down", "pages": 2})).result.ok
    assert ("scroll", 2) in ui.log


async def test_element_gone_before_approval_is_not_clicked():
    h, ui = harness()
    desktop = h.confirmations.mint_resolver(OriginKind.DESKTOP)
    out = await call(h, "ui_click", {"target": "Send"})
    ui.window = [e for e in ui.window if e.label != "Send"]
    desktop.approve(out.confirmation_id)
    result = await asyncio.wait_for(out.outcome, 2)
    assert result.error_code == "not_found" and ui.log == []


async def test_stale_or_invented_refs_are_rejected():
    h, ui = harness()
    out = await call(h, "ui_click", {"target": "e99"})
    assert out.result.error_code == "not_found" and "ui_inspect" in out.result.message
    out = await call(h, "ui_click", {"target": "//button[@id='skip']"})
    assert out.result.error_code == "not_found" and ui.log == []
