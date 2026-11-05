"""Hand poses from 21 hand landmarks, and a detector that turns held poses into gestures.

Pure geometry, no camera or ML imports, so it is cheap to test. Landmarks follow
the common 21-point hand layout (0 wrist, 4 thumb tip, 8/12/16/20 finger tips,
6/10/14/18 the middle joints of those fingers), in normalised image units.

A pose only becomes a gesture after it is held steadily for a moment, and each
gesture then needs the hand to relax (or change pose) plus a cooldown before it
can fire again, so waving at the screen or resting a hand nearby does nothing.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from enum import StrEnum

Point = tuple[float, float]

WRIST, THUMB_TIP, INDEX_TIP, MIDDLE_MCP = 0, 4, 8, 9
FINGERS = ((8, 6), (12, 10), (16, 14), (20, 18))  # (tip, middle joint)

PINCH_RATIO = 0.33  # thumb-index gap / hand size, below this = pinching
OPEN_GAP_RATIO = 0.6  # thumb-index gap must be at least this for an open palm
EXTENDED_RATIO = 1.15  # tip at least this much farther from the wrist than its joint

HOLD_S = 0.6
COOLDOWN_S = 1.5


class Pose(StrEnum):
    NONE = "none"
    OPEN_PALM = "open_palm"
    PINCH = "pinch"


def _dist(a: Point, b: Point) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def classify(points: Sequence[Point] | None) -> Pose:
    if points is None or len(points) < 21:
        return Pose.NONE
    size = _dist(points[WRIST], points[MIDDLE_MCP])
    if size < 1e-3:
        return Pose.NONE
    gap = _dist(points[THUMB_TIP], points[INDEX_TIP]) / size
    if gap < PINCH_RATIO:
        return Pose.PINCH
    wrist = points[WRIST]
    extended = all(
        _dist(points[tip], wrist) > _dist(points[joint], wrist) * EXTENDED_RATIO
        for tip, joint in FINGERS
    )
    if extended and gap > OPEN_GAP_RATIO:
        return Pose.OPEN_PALM
    return Pose.NONE


class GestureDetector:
    def __init__(self, hold_s: float = HOLD_S, cooldown_s: float = COOLDOWN_S) -> None:
        self._hold_s = hold_s
        self._cooldown_s = cooldown_s
        self._pose = Pose.NONE
        self._since = 0.0
        self._fired = False
        self._last_fire = -math.inf

    def feed(self, pose: Pose, now: float) -> Pose | None:
        """Returns the gesture that just fired, if any."""
        if pose != self._pose:
            self._pose, self._since, self._fired = pose, now, False
            return None
        if (
            pose is Pose.NONE
            or self._fired
            or now - self._since < self._hold_s
            or now - self._last_fire < self._cooldown_s
        ):
            return None
        self._fired = True
        self._last_fire = now
        return pose

    def reset(self) -> None:
        self._pose, self._fired = Pose.NONE, False
