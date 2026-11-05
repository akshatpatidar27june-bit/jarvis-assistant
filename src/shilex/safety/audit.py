"""Audit trail contract for tool executions."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


@dataclass(frozen=True)
class ToolAuditRecord:
    ts: datetime
    tool_id: str
    decision: str  # allow | confirm | deny | invalid
    outcome: str  # ok | error code | rejected | expired | cancelled
    duration_ms: int | None
    args_redacted: str
    detail: str = ""


class ToolAudit(Protocol):
    async def record_tool_call(self, record: ToolAuditRecord) -> None: ...


class NullAudit:
    async def record_tool_call(self, record: ToolAuditRecord) -> None:
        return None
