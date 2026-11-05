"""Keeps the realtime connection alive: retries with exponential backoff and jitter.

The supervisor owns no protocol details. It repeatedly calls ``run_session``
(which connects and pumps until the connection ends) and decides what to do
when it returns or raises. It never lets the assistant silently freeze: every
transition is published as ``connection.state_changed``.
"""

from __future__ import annotations

import asyncio
import logging
import random
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from shilex.ai.events import ConnectionStateChanged, ConnState
from shilex.ai.provider import ProviderError
from shilex.core.events import EventBus

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class BackoffPolicy:
    base_s: float = 1.0
    factor: float = 2.0
    cap_s: float = 30.0
    offline_after: int = 4  # consecutive failures before reporting OFFLINE
    offline_retry_s: float = 60.0

    def delay(self, attempt: int, rng: random.Random) -> float:
        """'Equal jitter': half deterministic, half random, never near zero."""
        if attempt >= self.offline_after:
            ceiling = self.offline_retry_s
        else:
            ceiling = min(self.cap_s, self.base_s * self.factor ** max(0, attempt - 1))
        return ceiling / 2 + rng.uniform(0, ceiling / 2)


# Called with a callback to invoke once the connection is established.
RunSession = Callable[[Callable[[], None]], Awaitable[None]]
Sleep = Callable[[float], Awaitable[None]]


class ConnectionSupervisor:
    def __init__(
        self,
        run_session: RunSession,
        bus: EventBus,
        *,
        service: str = "ai",
        policy: BackoffPolicy | None = None,
        rng: random.Random | None = None,
    ) -> None:
        self._run_session = run_session
        self._bus = bus
        self._service = service
        self._policy = policy or BackoffPolicy()
        self._rng = rng or random.Random()
        self._stop = asyncio.Event()
        self._wake = asyncio.Event()
        self._task: asyncio.Task[None] | None = None
        self.state = ConnState.STANDBY

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    def start(self) -> None:
        if self.running:
            self.retry_now()
            return
        self._stop.clear()
        self._task = asyncio.get_running_loop().create_task(self._loop(), name="ai-supervisor")

    async def stop(self, reason: str = "") -> None:
        self._stop.set()
        self._wake.set()
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        self._publish(ConnState.STANDBY, reason)

    def retry_now(self) -> None:
        """Skip the current backoff wait (e.g. user pressed the mic)."""
        self._wake.set()

    async def _loop(self) -> None:
        failures = 0
        ever_connected = False
        while not self._stop.is_set():
            first = not (failures or ever_connected)
            self._publish(ConnState.CONNECTING if first else ConnState.RECONNECTING)
            recovered = failures > 0
            connected_this_run = False

            def on_connected(recovered: bool = recovered) -> None:
                nonlocal failures, ever_connected, connected_this_run
                failures = 0
                ever_connected = True
                connected_this_run = True
                self._publish(ConnState.RECOVERED if recovered else ConnState.CONNECTED)
                if recovered:
                    self._publish(ConnState.CONNECTED)

            try:
                await self._run_session(on_connected)
                if self._stop.is_set():
                    break
                if connected_this_run:
                    # Clean end (server go-away, tool set changed): reconnect at once.
                    log.info("session ended cleanly; reconnecting")
                    continue
                failures += 1
                detail = "the connection closed immediately"
            except asyncio.CancelledError:
                raise
            except ProviderError as exc:
                if not exc.retryable:
                    log.error("non-retryable provider error: %s", exc)
                    self._publish(ConnState.OFFLINE, exc.user_message, needs_user_action=True)
                    await self._wait(None)
                    failures = 0
                    continue
                failures += 1
                detail = exc.user_message
                log.warning("live session failed (attempt %d): %s", failures, exc)
            except Exception as exc:
                log.exception("session crashed")
                failures += 1
                detail = f"Unexpected error ({type(exc).__name__})"

            delay = self._policy.delay(failures, self._rng)
            offline = failures >= self._policy.offline_after
            state = ConnState.OFFLINE if offline else ConnState.BACKOFF
            self._publish(state, f"Connection interrupted — {detail}", retry_in_s=round(delay, 1))
            await self._wait(delay)

    async def _wait(self, seconds: float | None) -> None:
        self._wake.clear()
        try:
            await asyncio.wait_for(self._wake.wait(), timeout=seconds)
        except TimeoutError:
            pass

    def _publish(
        self,
        state: ConnState,
        detail: str = "",
        *,
        retry_in_s: float | None = None,
        needs_user_action: bool = False,
    ) -> None:
        self.state = state
        self._bus.publish(
            ConnectionStateChanged(
                service=self._service,
                state=state,
                detail=detail,
                retry_in_s=retry_in_s,
                needs_user_action=needs_user_action,
            )
        )
