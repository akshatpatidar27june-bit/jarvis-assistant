import asyncio

from shilex.safety.risk import OriginKind, RiskLevel
from shilex.tasks.model import TaskState
from shilex.tools.executor import CallOrigin, Completed, Deferred, ToolCall
from shilex.tools.spec import ToolSpec
from tests.fakes.tools import EchoArgs, SentLog, echo_spec, make_harness, send_spec


async def test_safe_tool_runs_immediately():
    h = make_harness(echo_spec())
    out = await h.executor.execute(ToolCall("echo", {"text": "namaste"}, correlation_id="t1"))
    assert isinstance(out, Completed) and out.result.ok
    assert out.result.data == {"echoed": "namaste"}
    assert h.tasks.recent()[0].state is TaskState.COMPLETED
    assert h.audit.records[-1].decision == "allow"


async def test_unknown_tool_and_invalid_args():
    h = make_harness(echo_spec())
    out = await h.executor.execute(ToolCall("nope", {}))
    assert out.result.error_code == "unknown_tool"
    out = await h.executor.execute(ToolCall("echo", {"text": ""}))
    assert out.result.error_code == "invalid_arguments" and "text" in out.result.message


async def test_risky_tool_defers_until_desktop_approval():
    sent = SentLog()
    h = make_harness(send_spec(sent))
    desktop = h.confirmations.mint_resolver(OriginKind.DESKTOP)
    out = await h.executor.execute(ToolCall("send_message", {"to": "Rahul", "body": "late"}))
    assert isinstance(out, Deferred)
    assert out.interim_result().data["status"] == "awaiting_user_confirmation"
    assert sent.sent == []  # nothing happens before approval
    assert h.tasks.active()[0].state is TaskState.WAITING_CONFIRMATION

    assert desktop.approve(out.confirmation_id).ok
    final = await asyncio.wait_for(out.outcome, 1)
    assert final.ok and sent.sent == [("Rahul", "late")]
    assert h.tasks.recent()[0].state is TaskState.COMPLETED


async def test_rejected_action_never_runs():
    sent = SentLog()
    h = make_harness(send_spec(sent))
    desktop = h.confirmations.mint_resolver(OriginKind.DESKTOP)
    out = await h.executor.execute(ToolCall("send_message", {"to": "Rahul", "body": "x"}))
    desktop.reject(out.confirmation_id)
    final = await asyncio.wait_for(out.outcome, 1)
    assert not final.ok and final.error_code == "confirmation_rejected"
    assert sent.sent == []
    assert h.tasks.recent()[0].state is TaskState.CANCELLED


async def test_model_cannot_approve_by_calling_tools_again():
    """Repeating the call (or claiming approval in args) just creates a new request."""
    sent = SentLog()
    h = make_harness(send_spec(sent))
    first = await h.executor.execute(ToolCall("send_message", {"to": "R", "body": "x"}))
    second = await h.executor.execute(
        ToolCall("send_message", {"to": "R", "body": "x", "approved": True})
    )
    # Same action again: the open request is reused, never auto-approved.
    assert isinstance(second, Deferred) and second.confirmation_id == first.confirmation_id
    assert len(h.confirmations.pending()) == 1
    third = await h.executor.execute(ToolCall("send_message", {"to": "R", "body": "changed"}))
    assert third.confirmation_id != first.confirmation_id
    await asyncio.sleep(0.01)
    assert sent.sent == []
    h.confirmations.cancel_all("test")
    await asyncio.gather(first.outcome, third.outcome)


async def test_expired_confirmation_never_runs():
    sent = SentLog()
    h = make_harness(send_spec(sent), timeout_s=0.05)
    out = await h.executor.execute(ToolCall("send_message", {"to": "R", "body": "x"}))
    final = await asyncio.wait_for(out.outcome, 1)
    assert final.error_code == "confirmation_expired" and sent.sent == []


async def test_timeout_and_crash_are_normalised():
    async def slow(args, ctx):
        await asyncio.sleep(1)

    async def crash(args, ctx):
        raise RuntimeError("secret internals")

    base = dict(description="x", input_model=EchoArgs, risk=RiskLevel.READ_ONLY)
    h = make_harness(
        ToolSpec(
            id="t.slow",
            model_name="slow",
            display_name="Slow",
            handler=slow,
            timeout_s=0.05,
            **base,
        ),
        ToolSpec(id="t.crash", model_name="crash", display_name="Crash", handler=crash, **base),
    )
    out = await h.executor.execute(ToolCall("slow", {"text": "a"}))
    assert out.result.error_code == "timeout"
    out = await h.executor.execute(ToolCall("crash", {"text": "a"}))
    assert out.result.error_code == "internal_error"
    assert "secret internals" not in out.result.message
    assert h.tasks.recent()[0].state is TaskState.FAILED


async def test_hidden_tools_only_reachable_by_user_actions():
    spec = echo_spec()
    hidden = ToolSpec(
        **{**spec.__dict__, "id": "test.hidden", "model_name": "hidden", "model_visible": False}
    )
    h = make_harness(hidden)
    out = await h.executor.execute(ToolCall("hidden", {"text": "a"}))
    assert out.result.error_code == "unknown_tool"
    out = await h.executor.execute(
        ToolCall("test.hidden", {"text": "a"}, origin=CallOrigin.USER_QUICK_ACTION)
    )
    assert out.result.ok


async def test_edited_request_replaces_pending_one():
    sent = SentLog()
    h = make_harness(send_spec(sent))
    first = await h.executor.execute(ToolCall("send_message", {"to": "Rahul", "body": "late"}))
    second = await h.executor.execute(
        ToolCall("send_message", {"to": "Rahul", "body": "15 min late"})
    )
    assert first.confirmation_id != second.confirmation_id
    assert [p.id for p in h.confirmations.pending()] == [second.confirmation_id]
    assert (await asyncio.wait_for(first.outcome, 1)).error_code == "confirmation_cancelled"
    other = await h.executor.execute(ToolCall("send_message", {"to": "Priya", "body": "hi"}))
    assert len(h.confirmations.pending()) == 2  # different recipient is kept
    h.confirmations.cancel_all("t")
    await asyncio.gather(second.outcome, other.outcome)
    assert sent.sent == []
