"""Tool declaration types."""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict

from shilex.safety.confirmation import ConfirmationPreview
from shilex.safety.risk import Permission, RiskLevel
from shilex.tools.context import ToolContext


class ToolResult(BaseModel):
    """Normalised outcome returned to the model and shown in the UI."""

    model_config = ConfigDict(frozen=True)

    ok: bool
    message: str = ""  # concise, user-safe; the model may paraphrase it
    data: dict[str, Any] = {}
    error_code: str | None = None

    @classmethod
    def success(cls, message: str = "", **data: Any) -> ToolResult:
        return cls(ok=True, message=message, data=data)

    @classmethod
    def failure(cls, code: str, message: str, **data: Any) -> ToolResult:
        return cls(ok=False, error_code=code, message=message, data=data)

    def for_model(self) -> dict[str, Any]:
        message = self.message
        if not self.ok:
            # Spelled out: models have claimed success after a failed call.
            prefix = (
                "NOT DONE YET, ask the user: "
                if self.error_code in CLARIFICATION_CODES
                else "NOT DONE, it failed: "
            )
            message = prefix + message
        out: dict[str, Any] = {"ok": self.ok, "message": message}
        if self.data:
            out["data"] = self.data
        if self.error_code:
            out["error"] = self.error_code
        return out


# Error codes meaning "ask the user", not "something broke".
CLARIFICATION_CODES = frozenset(
    {"ambiguous", "not_found", "needs_clarification", "permission_needed"}
)


class HealthState(StrEnum):
    OK = "ok"
    DEGRADED = "degraded"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True)
class ToolHealth:
    state: HealthState
    detail: str = ""


Handler = Callable[[Any, ToolContext], Awaitable[ToolResult]]
PreviewBuilder = Callable[[Any], ConfirmationPreview]
# Resolves fuzzy input (an app name, a contact) into exact arguments *before*
# confirmation, so the user approves precisely what will run. May return a
# ToolResult to stop early (e.g. ambiguous match -> ask the user).
Preparer = Callable[[Any, ToolContext], Awaitable["BaseModel | ToolResult"]]
HealthCheck = Callable[[], Awaitable[ToolHealth]]

_NAME_RE = re.compile(r"^[a-z][a-z0-9_]{2,63}$")
_ID_RE = re.compile(r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$")


@dataclass(frozen=True)
class ToolSpec:
    id: str  # stable namespaced id, e.g. "system.open_application"
    model_name: str  # name the model calls, e.g. "open_application"
    display_name: str  # shown in the task panel, e.g. "Open application"
    description: str  # for the model: when and how to use the tool
    input_model: type[BaseModel]
    handler: Handler
    risk: RiskLevel
    permissions: frozenset[Permission] = frozenset()
    timeout_s: float = 15.0
    planned_steps: tuple[str, ...] = ()
    prepare: Preparer | None = None
    preview: PreviewBuilder | None = None
    # Raise the risk based on the prepared target (e.g. clicking a "Send" button).
    risk_for: Callable[[Any], RiskLevel] | None = None
    # The app a prepared screen step acts in, for "Always allow in <app>" (safety/standing.py).
    allow_scope: Callable[[Any], str] | None = None
    health: HealthCheck | None = None
    model_visible: bool = True
    tags: frozenset[str] = field(default_factory=frozenset)

    def __post_init__(self) -> None:
        if not _ID_RE.match(self.id):
            raise ValueError(f"invalid tool id {self.id!r}")
        if not _NAME_RE.match(self.model_name):
            raise ValueError(f"invalid model name {self.model_name!r}")
        if not self.description.strip():
            raise ValueError(f"tool {self.id} needs a description")
        if self.timeout_s <= 0:
            raise ValueError("timeout must be positive")
        if self.risk >= RiskLevel.EXTERNAL_COMMS and self.preview is None:
            raise ValueError(f"tool {self.id} requires confirmation and must define a preview")

    def build_preview(self, args: BaseModel) -> ConfirmationPreview:
        if self.preview is not None:
            return self.preview(args)
        return ConfirmationPreview(title=self.display_name)
