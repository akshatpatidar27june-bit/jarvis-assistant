"""Hand gestures: the webcam as a hands-free remote for the conversation.

* Open palm (held a moment): stop — the same as the Stop button.
* Pinch, thumb to index finger (held a moment): mic on/off — the same as the mic button.

Off until the user turns it on from the dashboard, never on at launch, and it
switches itself off after a few minutes without a hand in view. Gestures only
press buttons the user could press anyway; they never approve a confirmation.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable, Mapping
from pathlib import Path
from typing import ClassVar

from shilex.ai.events import UserNotice
from shilex.core.events import EventBus, EventPayload
from shilex.vision.gestures import GestureDetector, Point, Pose, classify
from shilex.vision.hand_camera import HandCamera, HandCameraError

log = logging.getLogger(__name__)

IDLE_OFF_S = 300.0

GestureAction = Callable[[], Awaitable[object]]


class HandGestureState(EventPayload):
    event_type: ClassVar[str] = "gestures.state"

    active: bool
    hand_visible: bool = False


class HandGestureFired(EventPayload):
    event_type: ClassVar[str] = "gestures.fired"

    gesture: str


class HandGestures:
    def __init__(
        self,
        bus: EventBus,
        cache_dir: Path,
        actions: Mapping[Pose, GestureAction],
        camera_factory: Callable[..., HandCamera] = HandCamera,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._bus = bus
        self._clock = clock
        self._actions = dict(actions)
        self._detector = GestureDetector()
        self._camera = camera_factory(cache_dir, self._on_hand, self._on_error)
        self._loop: asyncio.AbstractEventLoop | None = None
        self._active = False
        self._starting = False
        self._hand_visible = False
        self._last_hand = 0.0
        self._tasks: set[asyncio.Task[object]] = set()

    @property
    def active(self) -> bool:
        return self._active

    async def start(self) -> None:
        if self._active or self._starting:
            return  # a second click while the camera is still warming up
        self._starting = True
        self._loop = asyncio.get_running_loop()
        self._detector.reset()
        self._last_hand = self._clock()
        try:
            await asyncio.to_thread(self._camera.start)
        finally:
            self._starting = False
        self._active = True
        self._publish()
        log.info("hand gestures on")

    async def stop(self, reason: str = "") -> None:
        if not self._active:
            return
        self._active = False
        self._hand_visible = False
        await asyncio.to_thread(self._camera.stop)
        self._publish()
        if reason:
            self._bus.publish(UserNotice(level="info", message=reason, code="gestures"))
        log.info("hand gestures off%s", f" ({reason})" if reason else "")

    async def toggle(self) -> bool:
        if self._starting:
            return False
        if self._active:
            await self.stop()
            return False
        try:
            await self.start()
        except HandCameraError as exc:
            self._bus.publish(
                UserNotice(level="warning", message=exc.user_message, code="gestures")
            )
            return False
        return True

    # -- camera thread -> core loop ---------------------------------------------------

    def _on_hand(self, points: list[Point] | None) -> None:
        now = self._clock()
        loop = self._loop
        if loop is None:
            return
        visible = points is not None
        if visible:
            self._last_hand = now
        if visible != self._hand_visible:
            self._hand_visible = visible
            loop.call_soon_threadsafe(self._publish)
        if now - self._last_hand > IDLE_OFF_S:
            self._schedule(loop, self.stop("Hand gestures turned off: no hand seen for a while."))
            return
        fired = self._detector.feed(classify(points), now)
        if fired is not None:
            loop.call_soon_threadsafe(self._fire, fired)

    def _on_error(self, message: str) -> None:
        if self._loop is not None:
            self._schedule(self._loop, self.stop(message))

    def _schedule(self, loop: asyncio.AbstractEventLoop, coro: Awaitable[object]) -> None:
        asyncio.run_coroutine_threadsafe(coro, loop)  # type: ignore[arg-type]

    # -- core loop -------------------------------------------------------------------

    def _fire(self, gesture: Pose) -> None:
        action = self._actions.get(gesture)
        if not self._active or action is None:
            return
        log.info("gesture: %s", gesture)
        self._bus.publish(HandGestureFired(gesture=gesture.value))
        task: asyncio.Task[object] = asyncio.ensure_future(action())
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    def _publish(self) -> None:
        self._bus.publish(HandGestureState(active=self._active, hand_visible=self._hand_visible))
