"""Runs health checks concurrently with per-check timeouts."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from shilex.core.clock import Clock
from shilex.core.events import EventBus
from shilex.diagnostics.report import (
    CheckResult,
    CheckStatus,
    DiagnosticReport,
    DiagnosticsCompleted,
)

log = logging.getLogger(__name__)

CheckFn = Callable[[], Awaitable[CheckResult]]


@dataclass(frozen=True)
class DiagnosticCheck:
    id: str
    label: str
    run: CheckFn
    timeout_s: float = 10.0


class DiagnosticsRunner:
    def __init__(self, bus: EventBus, clock: Clock) -> None:
        self._bus = bus
        self._clock = clock
        self._checks: list[DiagnosticCheck] = []
        self.last_report: DiagnosticReport | None = None

    def add(self, check: DiagnosticCheck) -> None:
        self._checks.append(check)

    async def run_all(self) -> DiagnosticReport:
        results = await asyncio.gather(*(self._run_one(c) for c in self._checks))
        report = DiagnosticReport(created_at=self._clock.now(), results=tuple(results))
        self.last_report = report
        self._bus.publish(DiagnosticsCompleted(report=report))
        return report

    async def _run_one(self, check: DiagnosticCheck) -> CheckResult:
        started = time.perf_counter()
        try:
            async with asyncio.timeout(check.timeout_s):
                result = await check.run()
        except TimeoutError:
            result = CheckResult(
                id=check.id, label=check.label, status=CheckStatus.FAIL, detail="Timed out"
            )
        except Exception as exc:
            log.exception("diagnostic %s crashed", check.id)
            result = CheckResult(
                id=check.id,
                label=check.label,
                status=CheckStatus.FAIL,
                detail=f"Check failed ({type(exc).__name__})",
            )
        elapsed = int((time.perf_counter() - started) * 1000)
        return result.model_copy(update={"duration_ms": elapsed, "label": check.label})
