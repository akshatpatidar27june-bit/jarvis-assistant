"""Diagnostic result types and the copyable, redacted report."""

from __future__ import annotations

import platform
from datetime import datetime
from enum import StrEnum
from typing import ClassVar

from pydantic import BaseModel, ConfigDict

from shilex.branding import APP_DISPLAY_NAME
from shilex.core.events import EventPayload
from shilex.credentials.redaction import redact
from shilex.version import APP_VERSION, BUILD_CHANNEL


class CheckStatus(StrEnum):
    OK = "ok"
    WARN = "warn"
    FAIL = "fail"
    SKIPPED = "skipped"

    @property
    def symbol(self) -> str:
        return {"ok": "✓", "warn": "⚠", "fail": "✗", "skipped": "-"}[self.value]


class CheckResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    label: str
    status: CheckStatus
    detail: str = ""
    fix: str = ""  # what the user can do about it
    duration_ms: int = 0


class DiagnosticReport(BaseModel):
    model_config = ConfigDict(frozen=True)

    created_at: datetime
    results: tuple[CheckResult, ...]

    @property
    def worst(self) -> CheckStatus:
        order = [CheckStatus.FAIL, CheckStatus.WARN, CheckStatus.OK, CheckStatus.SKIPPED]
        present = {r.status for r in self.results}
        return next((s for s in order if s in present), CheckStatus.OK)

    def to_text(self) -> str:
        width = max((len(r.label) for r in self.results), default=10) + 2
        lines = [
            f"{APP_DISPLAY_NAME} diagnostic report",
            f"Version {APP_VERSION} ({BUILD_CHANNEL}) · {platform.system()} "
            f"{platform.release()} · {platform.machine()} · Python {platform.python_version()}",
            f"Generated {self.created_at.isoformat(timespec='seconds')}",
            "",
        ]
        for r in self.results:
            line = f"{r.label.ljust(width)}{r.status.symbol} {r.detail}".rstrip()
            lines.append(line)
            if r.fix and r.status in (CheckStatus.WARN, CheckStatus.FAIL):
                lines.append(f"{'':{width}}  → {r.fix}")
        # Never include secrets, emails or phone numbers.
        return redact("\n".join(lines))


class DiagnosticsCompleted(EventPayload):
    event_type: ClassVar[str] = "diagnostics.completed"
    report: DiagnosticReport
