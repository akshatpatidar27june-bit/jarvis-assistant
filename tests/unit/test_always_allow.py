"""'Always allow': one routine screen step in one app, added only by a click; never risky ones."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

from shilex.app.gateway_pages import PageCommands
from shilex.safety.policy import AllowAllProbe, PolicyEngine
from shilex.safety.risk import OriginKind, RiskLevel
from shilex.safety.standing import allowed, offerable, rule
from tests.unit.test_ui_control import call, harness


def test_what_may_be_always_allowed():
    assert offerable("ui.type", RiskLevel.EXTERNAL_COMMS, "ChatGPT")  # typing and sending
    assert offerable("screen.click", RiskLevel.EXTERNAL_COMMS, "Claude")
    assert not offerable("ui.click", RiskLevel.DESTRUCTIVE, "ChatGPT")  # deleting: always asks
    assert not offerable("ui.click", RiskLevel.FINANCIAL, "ChatGPT")
    assert not offerable("whatsapp.send", RiskLevel.EXTERNAL_COMMS, "WhatsApp")  # not a screen step
    for app in ("Google Chrome", "WhatsApp", "Mail", "Microsoft Outlook", "System Settings",
                "1Password", "Terminal", "JARVIS", ""):  # fmt: skip
        assert not offerable("ui.type", RiskLevel.EXTERNAL_COMMS, app), app
    assert offerable("ui.click", RiskLevel.EXTERNAL_COMMS, "Outline")  # "line" is whole words only


def test_a_rule_is_checked_again_when_used():
    rules = [rule("ui.type", "ChatGPT"), rule("ui.click", "Google Chrome")]
    assert allowed(rules, "ui.type", RiskLevel.EXTERNAL_COMMS, "ChatGPT")
    assert not allowed(rules, "ui.type", RiskLevel.EXTERNAL_COMMS, "Claude")  # another app
    assert not allowed(rules, "ui.click", RiskLevel.EXTERNAL_COMMS, "Google Chrome")  # a browser
    assert not allowed(rules, "ui.type", RiskLevel.DESTRUCTIVE, "ChatGPT")


def with_rules(h, rules, stricter=()):
    h.executor._policy = PolicyEngine(
        AllowAllProbe(), stricter_tools=lambda: stricter, always_allow=lambda: rules
    )


async def test_an_always_allowed_step_runs_without_asking_and_others_still_ask():
    h, ui = harness()  # the app in front is "Notes"
    with_rules(h, [rule("ui.click", "Notes")])
    out = await call(h, "ui_click", {"target": "send"})
    assert out.result.ok and ui.log == [("press", "Send")]  # no approval card
    deleting = await call(h, "ui_click", {"target": "Delete note"})
    assert h.confirmations.pending()[0].tool_id == "ui.click"  # deleting still asks
    assert h.confirmations.pending()[0].allow_scope == ""  # and can't be always allowed
    h.confirmations.cancel_all("t")
    await deleting.outcome


async def test_a_tool_made_stricter_by_the_user_always_asks():
    h, ui = harness()
    with_rules(h, [rule("ui.click", "Notes")], stricter=("ui.click",))
    out = await call(h, "ui_click", {"target": "send"})
    assert h.confirmations.pending() and ui.log == []
    h.confirmations.cancel_all("t")
    await out.outcome


async def test_the_card_offers_it_and_a_click_adds_the_rule_then_approves():
    h, ui = harness()
    out = await call(h, "ui_click", {"target": "send"})
    request = h.confirmations.pending()[0]
    assert request.allow_scope == "Notes"

    settings = SimpleNamespace(
        current=SimpleNamespace(permissions=SimpleNamespace(always_allow=[]))
    )
    settings.update = lambda mutate: mutate(settings.current)
    core = SimpleNamespace(
        confirmations=h.confirmations,
        settings=settings,
        desktop_resolver=h.confirmations.mint_resolver(OriginKind.DESKTOP),
    )
    pages = PageCommands()
    pages._core = core  # type: ignore[assignment]
    assert await pages.approve_always(request.id)
    assert settings.current.permissions.always_allow == ["ui.click|Notes"]
    assert (await asyncio.wait_for(out.outcome, 2)).ok and ui.log == [("press", "Send")]

    await pages.always_allow_remove("ui.click|Notes")
    assert settings.current.permissions.always_allow == []
