"""Security-critical: the model must never be able to approve its own action."""

import asyncio
import inspect

import pytest

from shilex.safety.confirmation import (
    ConfirmationPreview,
    ConfirmationService,
    ConfirmationState,
    Resolver,
)
from shilex.safety.risk import OriginKind, RiskLevel
from tests.fakes.tools import make_harness


def _request(svc: ConfirmationService, origins=None, timeout_s=5.0, risk=RiskLevel.EXTERNAL_COMMS):
    return svc.request(
        tool_id="test.send",
        risk=risk,
        preview=ConfirmationPreview(title="Send"),
        args_digest="d" * 64,
        allowed_origins=origins or frozenset({OriginKind.DESKTOP, OriginKind.VOICE}),
        timeout_s=timeout_s,
    )


async def test_resolver_cannot_be_constructed_directly():
    h = make_harness()
    with pytest.raises(TypeError):
        Resolver(h.confirmations, OriginKind.DESKTOP, object())


async def test_each_resolver_minted_once():
    h = make_harness()
    h.confirmations.mint_resolver(OriginKind.DESKTOP)
    with pytest.raises(RuntimeError):
        h.confirmations.mint_resolver(OriginKind.DESKTOP)


async def test_forged_resolver_rejected():
    h = make_harness()
    h.confirmations.mint_resolver(OriginKind.DESKTOP)
    other = ConfirmationService(h.bus, h.clock).mint_resolver(OriginKind.DESKTOP)
    pending = _request(h.confirmations)
    assert other.approve(pending.id).ok is False
    assert pending.state is ConfirmationState.PENDING


async def test_desktop_approval_resolves_future():
    h = make_harness()
    desktop = h.confirmations.mint_resolver(OriginKind.DESKTOP)
    pending = _request(h.confirmations)
    assert desktop.approve(pending.id).ok
    assert await pending.wait() is ConfirmationState.APPROVED
    assert pending.resolved_by is OriginKind.DESKTOP
    assert desktop.approve(pending.id).ok is False  # no double resolve


async def test_voice_cannot_approve_destructive():
    h = make_harness()
    voice = h.confirmations.mint_resolver(OriginKind.VOICE)
    pending = _request(
        h.confirmations, origins=frozenset({OriginKind.DESKTOP}), risk=RiskLevel.DESTRUCTIVE
    )
    result = voice.approve(pending.id)
    assert not result.ok and "voice" in result.reason
    # Rejection by voice ("no, cancel") is always honoured.
    assert voice.reject(pending.id).ok
    assert await pending.wait() is ConfirmationState.REJECTED


async def test_expiry_by_timer():
    h = make_harness()
    pending = _request(h.confirmations, timeout_s=0.05)
    assert await asyncio.wait_for(pending.wait(), 1) is ConfirmationState.EXPIRED
    assert h.confirmations.pending() == []


async def test_expiry_by_clock_check():
    h = make_harness()
    desktop = h.confirmations.mint_resolver(OriginKind.DESKTOP)
    pending = _request(h.confirmations, timeout_s=60)
    h.clock.advance(61)
    assert desktop.approve(pending.id).ok is False
    assert pending.state is ConfirmationState.EXPIRED


async def test_cancel_all():
    h = make_harness()
    a, b = _request(h.confirmations), _request(h.confirmations)
    h.confirmations.cancel_all("stop")
    assert {a.state, b.state} == {ConfirmationState.CANCELLED}


async def test_events_published():
    h = make_harness()
    desktop = h.confirmations.mint_resolver(OriginKind.DESKTOP)
    pending = _request(h.confirmations)
    desktop.reject(pending.id)
    types = [e.type for e in h.events]
    assert types == ["confirmation.requested", "confirmation.resolved"]


def test_executor_and_context_have_no_resolver_path():
    """Static guard: no tool-reachable object may hold a Resolver."""
    from shilex.tools import context, executor

    for module in (executor, context):
        source = inspect.getsource(module)
        assert "mint_resolver" not in source
        assert "Resolver" not in source.replace("ConfirmationService", "")
