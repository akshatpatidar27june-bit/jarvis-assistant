from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from shilex.app import hand_gestures
from shilex.app.hand_gestures import HandGestures
from shilex.core.events import Event, EventBus
from shilex.vision.gestures import GestureDetector, Point, Pose, classify
from shilex.vision.hand_camera import HandCameraError


def _hand(*, pinch: bool = False, fingers_out: bool = True) -> list[Point]:
    """A simple upright right hand in normalised image coordinates (y grows down)."""
    pts: list[Point] = [(0.5, 0.5)] * 21
    pts[0] = (0.5, 0.9)  # wrist
    pts[9] = (0.5, 0.7)  # middle knuckle: hand size 0.2
    for (tip, joint), x in zip(
        ((8, 6), (12, 10), (16, 14), (20, 18)), (0.44, 0.5, 0.56, 0.62), strict=True
    ):
        pts[joint] = (x, 0.62)
        pts[tip] = (x, 0.48) if fingers_out else (x, 0.7)
    pts[4] = (0.45, 0.5) if pinch else (0.3, 0.7)  # thumb tip
    if pinch:
        pts[8] = (0.46, 0.51)
    return pts


def test_classify_poses() -> None:
    assert classify(_hand()) is Pose.OPEN_PALM
    assert classify(_hand(pinch=True)) is Pose.PINCH
    assert classify(_hand(fingers_out=False)) is Pose.NONE
    assert classify(None) is Pose.NONE
    assert classify([(0.0, 0.0)] * 5) is Pose.NONE


def test_detector_needs_hold_release_and_cooldown() -> None:
    d = GestureDetector(hold_s=0.5, cooldown_s=1.0)
    assert d.feed(Pose.OPEN_PALM, 0.0) is None
    assert d.feed(Pose.OPEN_PALM, 0.3) is None
    assert d.feed(Pose.OPEN_PALM, 0.6) is Pose.OPEN_PALM
    assert d.feed(Pose.OPEN_PALM, 2.0) is None  # still held: fires once only
    assert d.feed(Pose.NONE, 2.1) is None
    assert d.feed(Pose.PINCH, 2.2) is None
    assert d.feed(Pose.PINCH, 2.8) is Pose.PINCH
    d.feed(Pose.NONE, 2.9)
    d.feed(Pose.OPEN_PALM, 3.0)
    assert d.feed(Pose.OPEN_PALM, 3.6) is None  # within cooldown of the pinch
    assert d.feed(Pose.OPEN_PALM, 3.9) is Pose.OPEN_PALM


class FakeCamera:
    def __init__(self, cache_dir: Path, on_hand: Any, on_error: Any) -> None:
        self.on_hand = on_hand
        self.on_error = on_error
        self.running = False
        self.fail: HandCameraError | None = None

    def start(self) -> None:
        if self.fail is not None:
            raise self.fail
        self.running = True

    def stop(self) -> None:
        self.running = False


def _service(
    tmp_path: Path, calls: list[str], clock: list[float] | None = None
) -> tuple[HandGestures, FakeCamera, list[Event]]:
    now = clock if clock is not None else [0.0]
    bus = EventBus()
    events: list[Event] = []
    bus.subscribe(events.append)

    async def stop() -> None:
        calls.append("stop")

    async def mic() -> None:
        calls.append("mic")

    cams: list[FakeCamera] = []

    def factory(*args: Any) -> FakeCamera:
        cams.append(FakeCamera(*args))
        return cams[0]

    actions = {Pose.OPEN_PALM: stop, Pose.PINCH: mic}
    svc = HandGestures(bus, tmp_path, actions, factory, lambda: now[0])  # type: ignore[arg-type]
    return svc, cams[0], events


async def _drain() -> None:
    for _ in range(5):
        await asyncio.sleep(0)


async def test_gestures_press_buttons(tmp_path: Path) -> None:
    calls: list[str] = []
    clock = [100.0]
    svc, cam, events = _service(tmp_path, calls, clock)
    assert await svc.toggle() is True
    assert cam.running
    for _ in range(3):
        cam.on_hand(_hand())
        clock[0] += 0.4
    await _drain()
    assert calls == ["stop"]
    assert any(e.type == "gestures.fired" for e in events)
    assert await svc.toggle() is False
    assert not cam.running


async def test_camera_problem_becomes_a_notice(tmp_path: Path) -> None:
    svc, cam, events = _service(tmp_path, [])
    cam.fail = HandCameraError("Camera access is off.")
    assert await svc.toggle() is False
    assert not svc.active
    assert [e.payload.message for e in events if e.type == "notice"] == [  # type: ignore[attr-defined]
        "Camera access is off."
    ]


async def test_turns_off_when_no_hand_for_a_while(tmp_path: Path) -> None:
    clock = [0.0]
    svc, cam, _ = _service(tmp_path, [], clock)
    await svc.start()
    clock[0] = hand_gestures.IDLE_OFF_S + 1
    await asyncio.to_thread(cam.on_hand, None)
    for _ in range(20):
        await asyncio.sleep(0.01)
        if not svc.active:
            break
    assert not svc.active


async def test_second_click_while_starting_is_ignored(tmp_path: Path) -> None:
    svc, cam, events = _service(tmp_path, [])
    starts: list[int] = []
    release = asyncio.Event()
    loop = asyncio.get_running_loop()

    def slow_start() -> None:
        starts.append(1)
        asyncio.run_coroutine_threadsafe(release.wait(), loop).result()

    cam.start = slow_start  # type: ignore[method-assign]
    first = asyncio.create_task(svc.toggle())
    await asyncio.sleep(0.05)
    assert await svc.toggle() is False
    release.set()
    assert await first is True
    assert starts == [1]
    assert sum(1 for e in events if e.type == "gestures.state") == 1
