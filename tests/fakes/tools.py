"""Reusable fakes for tool/executor tests."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field

from shilex.core.clock import FakeClock
from shilex.core.events import EventBus
from shilex.safety.audit import ToolAuditRecord
from shilex.safety.confirmation import ConfirmationPreview, ConfirmationService, PreviewField
from shilex.safety.policy import AllowAllProbe, PolicyEngine
from shilex.safety.risk import RiskLevel
from shilex.tasks.engine import TaskEngine
from shilex.tools.context import ToolContext
from shilex.tools.executor import ToolExecutor
from shilex.tools.registry import ToolRegistry
from shilex.tools.spec import ToolResult, ToolSpec


class EchoArgs(BaseModel):
    text: str = Field(description="Text to echo", min_length=1)


class SendArgs(BaseModel):
    to: str
    body: str


@dataclass
class RecordingAudit:
    records: list[ToolAuditRecord] = field(default_factory=list)

    async def record_tool_call(self, record: ToolAuditRecord) -> None:
        self.records.append(record)


@dataclass
class SentLog:
    sent: list[tuple[str, str]] = field(default_factory=list)


def echo_spec() -> ToolSpec:
    async def handler(args: EchoArgs, ctx: ToolContext) -> ToolResult:
        with ctx.reporter.step("Echo"):
            pass
        return ToolResult.success(args.text, echoed=args.text)

    return ToolSpec(
        id="test.echo",
        model_name="echo",
        display_name="Echo",
        description="Echo text back.",
        input_model=EchoArgs,
        handler=handler,
        risk=RiskLevel.READ_ONLY,
    )


def send_spec(log: SentLog, risk: RiskLevel = RiskLevel.EXTERNAL_COMMS) -> ToolSpec:
    async def handler(args: SendArgs, ctx: ToolContext) -> ToolResult:
        with ctx.reporter.step("Send"):
            log.sent.append((args.to, args.body))
        return ToolResult.success("Sent.")

    def preview(args: SendArgs) -> ConfirmationPreview:
        return ConfirmationPreview(
            title=f"Send message to {args.to}",
            fields=(
                PreviewField(label="To", value=args.to),
                PreviewField(label="Message", value=args.body),
            ),
        )

    return ToolSpec(
        id="test.send",
        model_name="send_message",
        display_name="Send message",
        description="Send a message.",
        input_model=SendArgs,
        handler=handler,
        risk=risk,
        planned_steps=("Prepare", "Send"),
        preview=preview,
    )


@dataclass
class Harness:
    bus: EventBus
    clock: FakeClock
    registry: ToolRegistry
    tasks: TaskEngine
    confirmations: ConfirmationService
    audit: RecordingAudit
    executor: ToolExecutor
    events: list = field(default_factory=list)


def make_harness(*specs: ToolSpec, timeout_s: float = 5.0, platform=None) -> Harness:
    bus = EventBus()
    clock = FakeClock(datetime(2026, 10, 6, 20, 42, tzinfo=ZoneInfo("Asia/Kolkata")))
    registry = ToolRegistry()
    for spec in specs:
        registry.register(spec)
    tasks = TaskEngine(bus, clock)
    confirmations = ConfirmationService(bus, clock)
    audit = RecordingAudit()
    executor = ToolExecutor(
        registry=registry,
        policy=PolicyEngine(AllowAllProbe()),
        confirmations=confirmations,
        tasks=tasks,
        audit=audit,
        clock=clock,
        context_factory=lambda task, call: ToolContext(
            reporter=task,
            clock=clock,
            platform=platform,
            correlation_id=call.correlation_id,
            run_tool=lambda inner: executor.execute(inner),
        ),
        confirmation_timeout_s=lambda: timeout_s,
    )
    h = Harness(bus, clock, registry, tasks, confirmations, audit, executor)
    bus.subscribe(h.events.append)
    return h


async def settle() -> None:
    for _ in range(5):
        await asyncio.sleep(0)
