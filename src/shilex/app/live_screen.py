"""Live Screen: share what's on screen with the realtime model, privately and cheaply.

* Only frames that changed are sent (see vision.change.FrameGate); ~1 fps while
  things change, slowing to one check every few seconds when the screen is still.
* Never runs silently: state is published for an always-visible indicator.
* Pauses while a sensitive app (password manager, Keychain) is in front.
* Turns itself off after a few minutes without conversation.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from typing import ClassVar, Protocol

from shilex.ai.events import ConversationActivity, TranscriptUpdated, UserNotice
from shilex.branding import ASSISTANT_NAME
from shilex.config.schema import ScreenSettings
from shilex.core.events import EventBus, EventPayload
from shilex.platform.base import ScreenCapture, ScreenFrame
from shilex.vision.change import FrameGate

log = logging.getLogger(__name__)

FAST_INTERVAL_S = 1.0
SLOW_INTERVAL_S = 2.5
SLOW_AFTER_S = 10.0
CONSENT_WINDOW_S = 600.0
SEEN_MAX_AGE_S = 120.0  # coordinates from older frames are not trusted
TOP_STRIP = 0.08  # after an approval, more snapshots don't ask again for 10 min


class FrameSink(Protocol):
    async def send_video_frame(self, jpeg: bytes) -> bool: ...


class LiveScreenState(EventPayload):
    event_type: ClassVar[str] = "screen.state"

    active: bool
    paused: str = ""  # reason frames are being withheld, e.g. "Password manager in front"
    frames_sent: int = 0


class ScreenSnapshotTaken(EventPayload):
    event_type: ClassVar[str] = "screen.snapshot"


class LiveScreenError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.user_message = message


class LiveScreen:
    def __init__(
        self,
        bus: EventBus,
        capture: ScreenCapture | None,
        sink: FrameSink,
        settings: Callable[[], ScreenSettings],
    ) -> None:
        self._bus = bus
        self._capture = capture
        self._sink = sink
        self._settings = settings
        self._gate = FrameGate()
        self._task: asyncio.Task[None] | None = None
        self._frames = 0
        self._paused = ""
        self._last_activity = 0.0
        self._consent_until = 0.0
        self._last_seen: ScreenFrame | None = None
        self._last_seen_at = 0.0
        bus.subscribe(
            self._on_activity, types={ConversationActivity.event_type, TranscriptUpdated.event_type}
        )

    @property
    def active(self) -> bool:
        return self._task is not None and not self._task.done()

    def grant_consent(self) -> None:
        """The user approved sharing (or pressed the Screen button)."""
        self._consent_until = asyncio.get_running_loop().time() + CONSENT_WINDOW_S

    def has_consent(self) -> bool:
        try:
            now = asyncio.get_running_loop().time()
        except RuntimeError:
            return False
        return self.active or now < self._consent_until

    # -- control ---------------------------------------------------------------

    async def start(self) -> None:
        if self.active:
            return
        await self._ensure_ready()
        self._gate.reset()
        self._frames = 0
        self._paused = ""
        self._last_activity = asyncio.get_running_loop().time()
        self._task = asyncio.get_running_loop().create_task(self._loop(), name="live-screen")
        self._publish()
        log.info("live screen started")

    async def stop(self, reason: str = "") -> None:
        task, self._task = self._task, None
        if task is not None:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        self._paused = ""
        self._publish()
        if reason:
            self._bus.publish(UserNotice(level="info", message=f"Live Screen off — {reason}."))
        log.info("live screen stopped (%s)", reason or "requested")

    async def look_once(self) -> ScreenFrame:
        """Send a single current frame (for 'what's this error?')."""
        await self._ensure_ready()
        frame = await self._grab()
        if frame is None:
            raise LiveScreenError("Couldn't capture the screen.")
        if not await self._sink.send_video_frame(frame.jpeg):
            raise LiveScreenError("The AI isn't connected right now.")
        self._gate.mark_sent(frame.thumbnail)
        self._remember(frame)
        # Never silent: every snapshot is announced in the app.
        self._bus.publish(ScreenSnapshotTaken())
        message = f"📸 {ASSISTANT_NAME} took one snapshot of your screen."
        self._bus.publish(UserNotice(level="info", message=message))
        return frame

    async def look_for_agent(self) -> ScreenFrame:
        """One frame for the computer-use agent's planner (not streamed to the voice model).

        Same rules as any snapshot: permission, private apps excluded, announced in the app.
        It becomes the frame that screen_click positions refer to.
        """
        await self._ensure_ready()
        frame = await self._grab()
        if frame is None:
            raise LiveScreenError("Couldn't capture the screen.")
        self._remember(frame)
        self._bus.publish(ScreenSnapshotTaken())
        message = f"📸 {ASSISTANT_NAME} looked at your screen to do your task."
        self._bus.publish(UserNotice(level="info", message=message))
        return frame

    async def point_on_screen(self, x: float, y: float) -> tuple[float, float]:
        """Map a point in the last frame the model saw (0-1000 on each axis) to the
        screen — only if that frame is recent and the screen hasn't changed since."""
        frame = self._last_seen
        loop = asyncio.get_running_loop()
        if frame is None or loop.time() - self._last_seen_at > SEEN_MAX_AGE_S:
            raise LiveScreenError("I haven't looked at the screen recently. Look first.")
        current = await self._grab()
        if current is None:
            raise LiveScreenError("Couldn't capture the screen.")
        # Ignore the top strip: menu-bar clock and our own privacy pill live there.
        strip = max(1, int(frame.thumbnail.shape[0] * TOP_STRIP))
        check = FrameGate()
        check.mark_sent(frame.thumbnail[strip:])
        if check.changed(current.thumbnail[strip:]):
            raise LiveScreenError("The screen changed since I looked. Look again first.")
        left, top, width, height = frame.bounds
        if width <= 0 or height <= 0:
            raise LiveScreenError("Screen position unknown for this frame.")
        return left + width * x / 1000.0, top + height * y / 1000.0

    def _remember(self, frame: ScreenFrame) -> None:
        self._last_seen = frame
        self._last_seen_at = asyncio.get_running_loop().time()

    # -- internals -------------------------------------------------------------

    async def _ensure_ready(self) -> None:
        if self._capture is None:
            raise LiveScreenError("Live Screen isn't available on this system yet.")
        if not await asyncio.to_thread(self._capture.permitted):
            await asyncio.to_thread(self._capture.request_permission)
            raise LiveScreenError(
                "Screen Recording permission is needed: System Settings → Privacy & Security → "
                "Screen Recording → turn on Terminal, then restart JARVIS."
            )
        excluded = await self._excluded_app()
        if excluded:
            raise LiveScreenError("A private app (password manager) is in front; not sharing.")

    async def _excluded_app(self) -> bool:
        assert self._capture is not None
        front = await asyncio.to_thread(self._capture.frontmost_app)
        return front in set(self._settings().excluded_apps)

    async def _grab(self) -> ScreenFrame | None:
        assert self._capture is not None
        return await asyncio.to_thread(self._capture.capture)

    async def _loop(self) -> None:
        loop = asyncio.get_running_loop()
        last_change = loop.time()
        while True:
            settings = self._settings()
            if loop.time() - self._last_activity > settings.auto_off_minutes * 60:
                asyncio.get_running_loop().create_task(
                    self.stop(f"no conversation for {settings.auto_off_minutes} min")
                )
                return
            interval = (
                SLOW_INTERVAL_S if loop.time() - last_change > SLOW_AFTER_S else FAST_INTERVAL_S
            )
            try:
                if await self._excluded_app():
                    self._set_paused("Private app in front — not sharing")
                else:
                    self._set_paused("")
                    frame = await self._grab()
                    if (
                        frame is not None
                        and self._gate.changed(frame.thumbnail)
                        and await self._sink.send_video_frame(frame.jpeg)
                    ):
                        self._gate.mark_sent(frame.thumbnail)
                        self._remember(frame)
                        self._frames += 1
                        last_change = loop.time()
                        if self._frames % 10 == 1:
                            self._publish()
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("live screen frame failed")
            await asyncio.sleep(interval)

    def _set_paused(self, reason: str) -> None:
        if reason != self._paused:
            self._paused = reason
            self._publish()

    def _on_activity(self, _event: object) -> None:
        try:
            self._last_activity = asyncio.get_running_loop().time()
        except RuntimeError:
            pass

    def _publish(self) -> None:
        self._bus.publish(
            LiveScreenState(active=self.active, paused=self._paused, frames_sent=self._frames)
        )
