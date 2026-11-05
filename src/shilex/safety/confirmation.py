"""Application-level confirmation of risky actions.

Security model
--------------
* A request is created only by the ToolExecutor. It freezes a SHA-256 digest
  of the exact arguments that will run.
* A request can be resolved only through a ``Resolver`` capability. Resolvers
  are minted by this service at startup and handed explicitly to trusted
  input channels (desktop UI, voice listener, future paired devices). The AI
  provider, the conversation session and every tool receive no resolver, so
  nothing the model emits can approve anything.
* Each request lists which origins may approve it (voice is excluded for
  destructive/financial actions). Expired, cancelled or already-resolved
  requests cannot be approved.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Any, ClassVar, Protocol

from pydantic import BaseModel, ConfigDict

from shilex.core.clock import Clock
from shilex.core.events import EventBus, EventPayload
from shilex.core.ids import new_id
from shilex.safety.risk import OriginKind, RiskLevel

log = logging.getLogger(__name__)


class ConfirmationState(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


class PreviewField(BaseModel):
    model_config = ConfigDict(frozen=True)
    label: str
    value: str


class ConfirmationPreview(BaseModel):
    """What the user is shown. Built by the tool from validated arguments."""

    model_config = ConfigDict(frozen=True)
    title: str
    summary: str = ""
    fields: tuple[PreviewField, ...] = ()
    warning: str | None = None


class ConfirmationSnapshot(BaseModel):
    model_config = ConfigDict(frozen=True)
    id: str
    task_id: str | None
    tool_id: str
    risk: RiskLevel
    preview: ConfirmationPreview
    state: ConfirmationState
    allowed_origins: tuple[OriginKind, ...]
    created_at: datetime
    expires_at: datetime
    resolved_by: OriginKind | None = None
    allow_scope: str = ""  # the app for "Always allow in <app>" ("" = not offered)


class ConfirmationRequested(EventPayload):
    event_type: ClassVar[str] = "confirmation.requested"
    request: ConfirmationSnapshot


class ConfirmationResolved(EventPayload):
    event_type: ClassVar[str] = "confirmation.resolved"
    request: ConfirmationSnapshot


class ConfirmationAudit(Protocol):
    async def record_confirmation(
        self, snapshot: ConfirmationSnapshot, args_digest: str, evidence: dict[str, Any] | None
    ) -> None: ...


def digest_arguments(args: dict[str, Any]) -> str:
    canonical = json.dumps(args, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class Resolver:
    """Capability to resolve confirmations from one input channel."""

    __slots__ = ("_service", "kind")

    def __init__(self, service: ConfirmationService, kind: OriginKind, _token: object) -> None:
        if _token is not _MINT_TOKEN:
            raise TypeError("Resolvers are minted only by ConfirmationService.mint_resolver")
        self._service = service
        self.kind = kind

    def approve(self, request_id: str, evidence: dict[str, Any] | None = None) -> ResolveResult:
        return self._service._resolve(self, request_id, approve=True, evidence=evidence)

    def reject(self, request_id: str, evidence: dict[str, Any] | None = None) -> ResolveResult:
        return self._service._resolve(self, request_id, approve=False, evidence=evidence)


_MINT_TOKEN = object()


@dataclass(frozen=True)
class ResolveResult:
    ok: bool
    reason: str = ""


@dataclass
class PendingConfirmation:
    id: str
    task_id: str | None
    tool_id: str
    risk: RiskLevel
    preview: ConfirmationPreview
    args_digest: str
    allowed_origins: frozenset[OriginKind]
    created_at: datetime
    expires_at: datetime
    future: asyncio.Future[ConfirmationState]
    allow_scope: str = ""
    state: ConfirmationState = ConfirmationState.PENDING
    resolved_by: OriginKind | None = None
    _timer: asyncio.TimerHandle | None = field(default=None, repr=False)

    def snapshot(self) -> ConfirmationSnapshot:
        return ConfirmationSnapshot(
            id=self.id,
            task_id=self.task_id,
            tool_id=self.tool_id,
            risk=self.risk,
            preview=self.preview,
            state=self.state,
            allowed_origins=tuple(sorted(self.allowed_origins)),
            created_at=self.created_at,
            expires_at=self.expires_at,
            resolved_by=self.resolved_by,
            allow_scope=self.allow_scope,
        )

    async def wait(self) -> ConfirmationState:
        return await asyncio.shield(self.future)


class ConfirmationService:
    def __init__(self, bus: EventBus, clock: Clock, audit: ConfirmationAudit | None = None) -> None:
        self._bus = bus
        self._clock = clock
        self._audit = audit
        self._pending: dict[str, PendingConfirmation] = {}
        self._minted: dict[OriginKind, Resolver] = {}
        self._background: set[asyncio.Task[None]] = set()

    def mint_resolver(self, kind: OriginKind) -> Resolver:
        """Create the single resolver for a channel. Call once, at bootstrap."""
        if kind in self._minted:
            raise RuntimeError(f"resolver for {kind} already minted")
        resolver = Resolver(self, kind, _MINT_TOKEN)
        self._minted[kind] = resolver
        return resolver

    def request(
        self,
        *,
        tool_id: str,
        risk: RiskLevel,
        preview: ConfirmationPreview,
        args_digest: str,
        allowed_origins: frozenset[OriginKind],
        timeout_s: float,
        task_id: str | None = None,
        allow_scope: str = "",
    ) -> PendingConfirmation:
        loop = asyncio.get_running_loop()
        now = self._clock.now()
        pending = PendingConfirmation(
            id=new_id("cfm"),
            task_id=task_id,
            tool_id=tool_id,
            risk=risk,
            preview=preview,
            args_digest=args_digest,
            allowed_origins=allowed_origins,
            created_at=now,
            expires_at=now + timedelta(seconds=timeout_s),
            future=loop.create_future(),
            allow_scope=allow_scope,
        )
        pending._timer = loop.call_later(timeout_s, self._expire, pending.id)
        self._pending[pending.id] = pending
        self._bus.publish(ConfirmationRequested(request=pending.snapshot()))
        log.info("confirmation requested", extra={"cfm": pending.id, "tool": tool_id})
        return pending

    def find_pending(self, tool_id: str, args_digest: str) -> PendingConfirmation | None:
        for pending in self._pending.values():
            if pending.tool_id == tool_id and pending.args_digest == args_digest:
                return pending
        return None

    def pending(self) -> list[ConfirmationSnapshot]:
        return [p.snapshot() for p in self._pending.values()]

    def get(self, request_id: str) -> PendingConfirmation | None:
        return self._pending.get(request_id)

    def cancel(self, request_id: str, reason: str = "cancelled") -> None:
        pending = self._pending.get(request_id)
        if pending is not None:
            self._finish(pending, ConfirmationState.CANCELLED, None, {"reason": reason})

    def cancel_all(self, reason: str) -> None:
        for request_id in list(self._pending):
            self.cancel(request_id, reason)

    # -- internals ---------------------------------------------------------

    def _resolve(
        self,
        resolver: Resolver,
        request_id: str,
        *,
        approve: bool,
        evidence: dict[str, Any] | None,
    ) -> ResolveResult:
        if self._minted.get(resolver.kind) is not resolver:
            log.error("rejected resolve from an unknown resolver")
            return ResolveResult(False, "untrusted resolver")
        pending = self._pending.get(request_id)
        if pending is None:
            return ResolveResult(False, "no such pending request")
        if self._clock.now() >= pending.expires_at:
            self._expire(request_id)
            return ResolveResult(False, "request expired")
        if approve and resolver.kind not in pending.allowed_origins:
            return ResolveResult(False, f"{resolver.kind} approval not allowed for this action")
        state = ConfirmationState.APPROVED if approve else ConfirmationState.REJECTED
        self._finish(pending, state, resolver.kind, evidence)
        return ResolveResult(True)

    def _expire(self, request_id: str) -> None:
        pending = self._pending.get(request_id)
        if pending is not None:
            self._finish(pending, ConfirmationState.EXPIRED, None, None)

    def _finish(
        self,
        pending: PendingConfirmation,
        state: ConfirmationState,
        origin: OriginKind | None,
        evidence: dict[str, Any] | None,
    ) -> None:
        self._pending.pop(pending.id, None)
        if pending._timer is not None:
            pending._timer.cancel()
        pending.state = state
        pending.resolved_by = origin
        if not pending.future.done():
            pending.future.set_result(state)
        snapshot = pending.snapshot()
        self._bus.publish(ConfirmationResolved(request=snapshot))
        log.info("confirmation %s", state.value, extra={"cfm": pending.id, "origin": origin})
        if self._audit is not None:
            task = asyncio.get_running_loop().create_task(
                self._audit.record_confirmation(snapshot, pending.args_digest, evidence)
            )
            self._background.add(task)
            task.add_done_callback(self._background.discard)
