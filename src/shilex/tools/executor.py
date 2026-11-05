"""Runs tool calls through validation, policy, confirmation and the task engine.

Confirmation-gated calls return a ``Deferred`` outcome immediately so the model
can ask the user naturally ("Send this?"); the actual execution waits in the
background for a real user decision and its result is delivered later.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Protocol

from pydantic import BaseModel, ValidationError

from shilex.core.clock import Clock
from shilex.core.errors import ShilexError
from shilex.credentials.redaction import redact
from shilex.safety.audit import ToolAudit, ToolAuditRecord
from shilex.safety.confirmation import ConfirmationService, ConfirmationState, digest_arguments
from shilex.safety.policy import PolicyDecision, PolicyEngine, PolicySubject, Verdict
from shilex.safety.risk import OriginKind
from shilex.safety.standing import offerable
from shilex.tasks.engine import TaskEngine, TaskHandle
from shilex.tools.context import ToolContext
from shilex.tools.registry import ToolRegistry
from shilex.tools.spec import CLARIFICATION_CODES, ToolResult, ToolSpec

log = logging.getLogger(__name__)

CONFIRM_STEP = "Waiting for confirmation"


class CallOrigin(StrEnum):
    MODEL = "model"  # requested by the AI provider
    USER_QUICK_ACTION = "quick_action"  # direct user click (no AI involved)


@dataclass(frozen=True)
class ToolCall:
    name: str
    args: dict[str, Any]
    call_id: str = ""
    correlation_id: str | None = None
    origin: CallOrigin = CallOrigin.MODEL


@dataclass(frozen=True)
class Completed:
    result: ToolResult


@dataclass(frozen=True)
class Deferred:
    """Waiting for the user. ``outcome`` resolves to the final result."""

    confirmation_id: str
    summary: str
    outcome: asyncio.Task[ToolResult] = field(repr=False)
    voice_ok: bool = True  # may the user approve by saying yes?

    def interim_result(self) -> ToolResult:
        how = (
            "in the app (popup or panel) or by saying yes"
            if self.voice_ok
            else "by CLICKING Approve in the app; saying yes does NOT work for this one, so "
            "tell them to click"
        )
        return ToolResult(
            ok=True,
            message=(
                f"NOT DONE YET. The action is waiting for the user's approval {how}. Tell the "
                "user it is waiting. Do not say it was sent, played, clicked, closed or done "
                "until an [App notice] reports the result."
            ),
            data={"status": "awaiting_user_confirmation", "action": self.summary},
        )


Outcome = Completed | Deferred


class ToolRunner(Protocol):
    """What the voice session needs: the executor, or a router in front of it."""

    async def execute(self, call: ToolCall) -> Outcome: ...
    def cancel_background(self) -> None: ...


ContextFactory = Callable[[TaskHandle, ToolCall], ToolContext]


class ToolExecutor:
    def __init__(
        self,
        *,
        registry: ToolRegistry,
        policy: PolicyEngine,
        confirmations: ConfirmationService,
        tasks: TaskEngine,
        audit: ToolAudit,
        clock: Clock,
        context_factory: ContextFactory,
        confirmation_timeout_s: Callable[[], float] = lambda: 120.0,
    ) -> None:
        self._registry = registry
        self._policy = policy
        self._confirmations = confirmations
        self._tasks = tasks
        self._audit = audit
        self._clock = clock
        self._context_factory = context_factory
        self._confirmation_timeout_s = confirmation_timeout_s
        self._background: set[asyncio.Task[Any]] = set()
        self._deferred: dict[str, asyncio.Task[ToolResult]] = {}

    async def execute(self, call: ToolCall) -> Outcome:
        spec = self._resolve(call)
        if spec is None:
            result = ToolResult.failure("unknown_tool", f"No tool named {call.name!r}.")
            await self._record(call.name, "invalid", result, None, call.args)
            return Completed(result)

        try:
            args = spec.input_model.model_validate(call.args)
        except ValidationError as exc:
            problems = "; ".join(
                f"{'.'.join(map(str, e['loc'])) or 'input'}: {e['msg']}" for e in exc.errors()
            )
            result = ToolResult.failure("invalid_arguments", f"Invalid arguments: {problems}")
            await self._record(spec.id, "invalid", result, None, call.args)
            return Completed(result)

        decision = self._policy.decide(PolicySubject(spec.id, spec.risk, spec.permissions))
        if decision.verdict is Verdict.DENY:
            result = ToolResult.failure("permission_denied", f"Not allowed: {decision.reason}.")
            await self._record(spec.id, "deny", result, None, call.args)
            return Completed(result)

        task = self._tasks.create(
            spec.display_name,
            tool_id=spec.id,
            planned_steps=spec.planned_steps,
            correlation_id=call.correlation_id,
        )
        if spec.prepare is not None:
            prepared = await self._prepare(spec, args, task, call)
            if isinstance(prepared, ToolResult):
                self._finish_task(task, prepared)
                await self._record(spec.id, decision.verdict.value, prepared, None, call.args)
                return Completed(prepared)
            args = prepared
        if spec.risk_for is not None:
            raised = max(spec.risk, spec.risk_for(args))
            if raised != spec.risk:
                decision = self._policy.decide(PolicySubject(spec.id, raised, spec.permissions))
                if decision.verdict is Verdict.DENY:
                    result = ToolResult.failure(
                        "permission_denied", f"Not allowed: {decision.reason}."
                    )
                    self._finish_task(task, result)
                    await self._record(spec.id, "deny", result, None, call.args)
                    return Completed(result)
        if spec.preview is not None:
            task.rename(spec.build_preview(args).title)

        if decision.verdict is Verdict.ALLOW:
            return Completed(await self._run(spec, args, task, call, "allow"))
        risk = max(spec.risk, spec.risk_for(args)) if spec.risk_for is not None else spec.risk
        scope = spec.allow_scope(args) if spec.allow_scope is not None else ""
        if scope and self._policy.standing_allows(spec.id, risk, scope):
            log.info("%s in %s: always allowed by the user", spec.id, scope)
            return Completed(await self._run(spec, args, task, call, "always_allow"))
        return self._defer(spec, args, task, call, decision)

    def cancel_background(self) -> None:
        for task in list(self._background):
            task.cancel()

    # -- internals ---------------------------------------------------------

    def _resolve(self, call: ToolCall) -> ToolSpec | None:
        if call.origin is CallOrigin.MODEL:
            return self._registry.resolve_model_call(call.name)
        return self._registry.get(call.name)

    def _defer(
        self,
        spec: ToolSpec,
        args: BaseModel,
        task: TaskHandle,
        call: ToolCall,
        decision: PolicyDecision,
    ) -> Deferred:
        frozen = args.model_dump(mode="json")
        digest = digest_arguments(frozen)
        preview = spec.build_preview(args)
        existing = self._confirmations.find_pending(spec.id, digest)
        if existing is not None and existing.id in self._deferred:
            # The model repeated the same call (often right after the user said
            # "yes"). Reuse the open request instead of asking twice.
            task.cancel("Already waiting for your confirmation")
            return Deferred(
                existing.id,
                existing.preview.title,
                self._deferred[existing.id],
                OriginKind.VOICE in existing.allowed_origins,
            )
        for older in self._confirmations.pending():
            if older.tool_id == spec.id and older.preview.title == preview.title:
                # Same action on the same target with new content (the user edited
                # the message): the newer request replaces the older one.
                self._confirmations.cancel(older.id, "replaced by an edited version")
        task.await_confirmation(CONFIRM_STEP)
        risk = max(spec.risk, spec.risk_for(args)) if spec.risk_for is not None else spec.risk
        scope = spec.allow_scope(args) if spec.allow_scope is not None else ""
        pending = self._confirmations.request(
            tool_id=spec.id,
            risk=risk,
            preview=preview,
            args_digest=digest,
            allowed_origins=decision.origins,
            timeout_s=self._confirmation_timeout_s(),
            task_id=task.id,
            allow_scope=scope if offerable(spec.id, risk, scope) else "",
        )

        async def await_and_run() -> ToolResult:
            state = await pending.wait()
            approved = state is ConfirmationState.APPROVED
            task.confirmation_resolved(approved, CONFIRM_STEP)
            if not approved:
                result = ToolResult.failure(
                    f"confirmation_{state.value}",
                    f"The user did not approve this action ({state.value}). Nothing was done.",
                )
                task.cancel("Not approved" if state is ConfirmationState.REJECTED else state.value)
                await self._record(spec.id, "confirm", result, None, frozen)
                return result
            # Re-validate from the frozen copy and verify nothing changed.
            final_args = type(args).model_validate(frozen)
            if digest_arguments(final_args.model_dump(mode="json")) != digest:
                result = ToolResult.failure("integrity", "Action changed after approval.")
                task.fail("Integrity check failed")
                await self._record(spec.id, "confirm", result, None, frozen)
                return result
            return await self._run(spec, final_args, task, call, "confirm")

        outcome = asyncio.get_running_loop().create_task(await_and_run())
        self._background.add(outcome)
        self._deferred[pending.id] = outcome

        def forget(done: asyncio.Task[ToolResult]) -> None:
            self._background.discard(done)
            self._deferred.pop(pending.id, None)

        outcome.add_done_callback(forget)
        return Deferred(
            pending.id, preview.title, outcome, OriginKind.VOICE in pending.allowed_origins
        )

    async def _run(
        self, spec: ToolSpec, args: BaseModel, task: TaskHandle, call: ToolCall, decision: str
    ) -> ToolResult:
        task.start()
        ctx = self._context_factory(task, call)
        started = time.perf_counter()
        try:
            async with asyncio.timeout(spec.timeout_s):
                result = await spec.handler(args, ctx)
        except TimeoutError:
            result = ToolResult.failure("timeout", f"{spec.display_name} took too long.")
        except ShilexError as exc:
            log.warning("tool %s failed: %s", spec.id, exc)
            result = ToolResult.failure(exc.code, exc.user_message)
        except asyncio.CancelledError:
            task.cancel("Stopped")
            await self._record(spec.id, decision, None, started, args.model_dump(mode="json"))
            raise
        except Exception:
            log.exception("tool %s crashed", spec.id)
            result = ToolResult.failure("internal_error", f"{spec.display_name} failed.")
        if not isinstance(result, ToolResult):
            log.error("tool %s returned %r", spec.id, type(result))
            result = ToolResult.failure("internal_error", f"{spec.display_name} failed.")

        self._finish_task(task, result)
        await self._record(spec.id, decision, result, started, args.model_dump(mode="json"))
        return result

    async def _prepare(
        self, spec: ToolSpec, args: BaseModel, task: TaskHandle, call: ToolCall
    ) -> BaseModel | ToolResult:
        assert spec.prepare is not None
        task.start()
        ctx = self._context_factory(task, call)
        try:
            async with asyncio.timeout(spec.timeout_s):
                prepared = await spec.prepare(args, ctx)
        except TimeoutError:
            return ToolResult.failure("timeout", f"{spec.display_name} took too long.")
        except ShilexError as exc:
            return ToolResult.failure(exc.code, exc.user_message)
        except Exception:
            log.exception("prepare for %s crashed", spec.id)
            return ToolResult.failure("internal_error", f"{spec.display_name} failed.")
        if not isinstance(prepared, BaseModel | ToolResult):
            return ToolResult.failure("internal_error", f"{spec.display_name} failed.")
        return prepared

    @staticmethod
    def _finish_task(task: TaskHandle, result: ToolResult) -> None:
        if result.ok:
            task.complete()
        elif result.error_code in CLARIFICATION_CODES:
            task.cancel(result.message)
        else:
            task.fail(result.message)

    async def _record(
        self,
        tool_id: str,
        decision: str,
        result: ToolResult | None,
        started: float | None,
        args: dict[str, Any],
    ) -> None:
        outcome = "cancelled" if result is None else ("ok" if result.ok else result.error_code)
        duration = None if started is None else int((time.perf_counter() - started) * 1000)
        record = ToolAuditRecord(
            ts=self._clock.now(),
            tool_id=tool_id,
            decision=decision,
            outcome=outcome or "error",
            duration_ms=duration,
            args_redacted=redact(json.dumps(args, default=str, ensure_ascii=False))[:2000],
            detail="" if result is None else result.message[:500],
        )
        try:
            await self._audit.record_tool_call(record)
        except Exception:
            log.exception("audit write failed")
