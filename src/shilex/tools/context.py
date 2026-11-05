"""What a running tool can reach. Deliberately small: no resolver, no provider."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from shilex.core.clock import Clock

if TYPE_CHECKING:
    from shilex.tasks.engine import ProgressReporter


@dataclass(frozen=True)
class ToolContext:
    reporter: ProgressReporter
    clock: Clock
    # Platform services bundle (typed as Any here to keep tools/ free of a
    # platform import cycle; built-in tools cast it to PlatformServices).
    platform: Any
    correlation_id: str | None = None
    # Runs another tool through the same executor (policy, approvals, audit). For tools
    # that operate others, like the computer-use agent. Returns an executor Outcome.
    run_tool: Callable[[Any], Awaitable[Any]] | None = None
