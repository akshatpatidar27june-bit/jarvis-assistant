"""Decides whether a tool call may run, needs confirmation, or is denied."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from shilex.safety.risk import OS_GATED, OriginKind, Permission, RiskLevel, allowed_origins


class Verdict(StrEnum):
    ALLOW = "allow"
    CONFIRM = "confirm"
    DENY = "deny"


@dataclass(frozen=True)
class PolicyDecision:
    verdict: Verdict
    reason: str
    origins: frozenset[OriginKind] = frozenset()


class PermissionProbe(Protocol):
    def is_granted(self, permission: Permission) -> bool: ...


class AllowAllProbe:
    def is_granted(self, permission: Permission) -> bool:
        return True


@dataclass(frozen=True)
class PolicySubject:
    tool_id: str
    risk: RiskLevel
    permissions: frozenset[Permission]


# Lowest verdict each risk level may receive. User settings can only raise it.
_FLOOR: dict[RiskLevel, Verdict] = {
    RiskLevel.READ_ONLY: Verdict.ALLOW,
    RiskLevel.LOCAL_CHANGE: Verdict.ALLOW,
    RiskLevel.EXTERNAL_COMMS: Verdict.CONFIRM,
    RiskLevel.DESTRUCTIVE: Verdict.CONFIRM,
    RiskLevel.FINANCIAL: Verdict.CONFIRM,
}


class PolicyEngine:
    def __init__(
        self,
        probe: PermissionProbe,
        stricter_tools: Callable[[], Iterable[str]] = lambda: (),
        hands_free: Callable[[], bool] = lambda: False,
        always_allow: Callable[[], Iterable[str]] = lambda: (),
    ) -> None:
        self._probe = probe
        self._stricter_tools = stricter_tools
        self._hands_free = hands_free
        self._always_allow = always_allow

    def standing_allows(self, tool_id: str, risk: RiskLevel, app: str) -> bool:
        """The user's "Always allow" covers this step (never a tool they made stricter)."""
        from shilex.safety.standing import allowed

        if tool_id in set(self._stricter_tools()):
            return False
        return allowed(self._always_allow(), tool_id, risk, app)

    def decide(self, subject: PolicySubject) -> PolicyDecision:
        missing = [
            p for p in subject.permissions if p in OS_GATED and not self._probe.is_granted(p)
        ]
        if missing:
            names = ", ".join(sorted(p.value for p in missing))
            return PolicyDecision(Verdict.DENY, f"missing OS permission: {names}")

        verdict = _FLOOR[subject.risk]
        reason = f"risk floor for {subject.risk.label}"
        if verdict is Verdict.ALLOW and subject.tool_id in set(self._stricter_tools()):
            verdict, reason = Verdict.CONFIRM, "user requires confirmation for this tool"

        origins = (
            allowed_origins(subject.risk, self._hands_free())
            if verdict is Verdict.CONFIRM
            else frozenset()
        )
        return PolicyDecision(verdict, reason, origins)
