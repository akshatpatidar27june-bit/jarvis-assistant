"""Run a local command through the normal executor and report it truthfully (LOC-002).

No second executor: the command becomes an ordinary tool call, so permissions,
risk checks and approvals apply exactly as for the AI's own calls (Enter asks,
quitting asks...). The conversation shows what was said and what happened,
marked as done on this computer, so it's clear no AI was used.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

from shilex.ai.events import TranscriptUpdated
from shilex.core.events import EventBus
from shilex.core.ids import new_id
from shilex.local.commands import LocalCommand, parse
from shilex.tools.executor import CallOrigin, Completed, ToolCall, ToolRunner
from shilex.tools.spec import ToolResult

log = logging.getLogger(__name__)

# The command didn't fit after all (e.g. no app by that name): let the AI try instead.
FALL_THROUGH = frozenset({"not_found", "unknown_tool", "invalid_arguments", "ambiguous"})
LOCAL_TAG = "(on this computer, no AI used)"
LOCAL_ONLY_HELP = (
    "Local mode handles simple commands without AI: open or switch to an app, scroll up/"
    "down, new/next/close tab, go back, press a key, or “type …”. Switch to Hybrid or "
    "Cloud in Settings → AI for anything else."
)


@dataclass(frozen=True)
class LocalOutcome:
    handled: bool  # False: not a local command, or it didn't fit (the AI may try)
    result: ToolResult | None = None


class LocalCommands:
    def __init__(self, executor: ToolRunner, bus: EventBus) -> None:
        self._executor = executor
        self._bus = bus

    def understands(self, text: str) -> LocalCommand | None:
        return parse(text)

    async def run(self, text: str, final: bool = False) -> LocalOutcome:
        """Try ``text`` as a local command. ``final``: no AI to fall back to (offline or
        local mode), so a command that doesn't fit is reported instead of passed on."""
        command = parse(text)
        if command is None:
            return LocalOutcome(False)
        outcome = await self._executor.execute(
            ToolCall(command.tool_id, dict(command.args), origin=CallOrigin.USER_QUICK_ACTION)
        )
        result = outcome.result if isinstance(outcome, Completed) else await outcome.outcome
        if not result.ok and result.error_code in FALL_THROUGH and not final:
            log.info("local command didn't fit (%s); passing to the AI", result.error_code)
            return LocalOutcome(False, result)
        log.info("local command %s: %s", command.tool_id, "ok" if result.ok else result.error_code)
        self._show(text, f"{result.message} {LOCAL_TAG}")
        return LocalOutcome(True, result)

    def _show(self, said: str, reply: str) -> None:
        for role, line in (("user", said), ("assistant", reply)):
            self._bus.publish(
                TranscriptUpdated(
                    role="user" if role == "user" else "assistant",
                    turn_id=new_id("turn"),
                    text=line,
                    final=True,
                )
            )
