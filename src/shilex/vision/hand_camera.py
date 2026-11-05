"""Webcam hand tracking on a worker thread, entirely on this computer.

Frames are read at low resolution, turned into 21 hand landmarks by MediaPipe's
hand model, and dropped straight away: nothing is saved, logged or sent anywhere.
MediaPipe and OpenCV are an optional install (`uv sync --extra gestures`); the
hand model (Apache-2.0, from Google) is downloaded once and checked against a
pinned SHA-256 before it is ever loaded.
"""

from __future__ import annotations

import hashlib
import importlib.util
import logging
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx

from shilex.vision.gestures import Point

log = logging.getLogger(__name__)

MODEL_URL = (
    "https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
    "hand_landmarker/float16/1/hand_landmarker.task"
)
MODEL_SHA256 = "fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1"
MODEL_FILE = "hand_landmarker.task"
FRAME_W, FRAME_H = 320, 240
FRAME_INTERVAL_S = 1 / 12  # ~12 fps is plenty for held poses and keeps CPU low
OPEN_FAILURES_MAX = 30

HandCallback = Callable[[list[Point] | None], None]
ErrorCallback = Callable[[str], None]


class HandCameraError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.user_message = message


def gestures_installed() -> bool:
    return all(importlib.util.find_spec(m) is not None for m in ("mediapipe", "cv2"))


def ensure_model(cache_dir: Path) -> Path:
    path = cache_dir / MODEL_FILE
    if path.exists() and _sha256(path.read_bytes()) == MODEL_SHA256:
        return path
    try:
        response = httpx.get(MODEL_URL, timeout=60.0, follow_redirects=True)
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise HandCameraError("Couldn't download the hand model. Check the internet.") from exc
    if _sha256(response.content) != MODEL_SHA256:
        raise HandCameraError("The downloaded hand model didn't match; not using it.")
    cache_dir.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".part")
    tmp.write_bytes(response.content)
    tmp.replace(path)
    return path


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class HandCamera:
    """Calls ``on_hand`` from the worker thread with landmarks (or None) per frame."""

    def __init__(
        self,
        cache_dir: Path,
        on_hand: HandCallback,
        on_error: ErrorCallback | None = None,
        camera_index: int | None = None,  # None: the computer's own webcam
    ) -> None:
        self._cache_dir = cache_dir
        self._on_hand = on_hand
        self._on_error = on_error
        self._camera_index = camera_index
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()
        self._error: HandCameraError | None = None

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self, timeout_s: float = 120.0) -> None:
        """Blocking: returns once frames are flowing, or raises HandCameraError."""
        if self.running:
            return
        if not gestures_installed():
            raise HandCameraError(
                "Hand gestures need an extra download. Run: uv sync --extra gestures"
            )
        self._stop.clear()
        self._ready.clear()
        self._error = None
        self._thread = threading.Thread(target=self._run, name="shilex-hands", daemon=True)
        self._thread.start()
        if not self._ready.wait(timeout_s):
            self.stop()
            raise HandCameraError("The camera didn't start in time.")
        if self._error is not None:
            self.stop()
            raise self._error

    def stop(self) -> None:
        self._stop.set()
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(3.0)
        self._thread = None

    # -- worker thread ------------------------------------------------------------

    def _run(self) -> None:
        capture: Any = None
        landmarker: Any = None
        try:
            capture, landmarker = self._open()
            self._ready.set()
            self._loop(capture, landmarker)
        except HandCameraError as exc:
            self._fail(exc)
        except Exception:
            log.exception("hand tracking failed")
            self._fail(HandCameraError("Hand tracking stopped unexpectedly."))
        finally:
            self._ready.set()
            if landmarker is not None:
                landmarker.close()
            if capture is not None:
                capture.release()

    def _fail(self, error: HandCameraError) -> None:
        if not self._ready.is_set():
            self._error = error  # start() raises it
        elif self._on_error is not None:
            self._on_error(error.user_message)

    def _open(self) -> tuple[Any, Any]:
        index, name = self._camera_index or 0, "camera"
        if sys.platform == "darwin":
            from shilex.platform.macos.camera import ensure_camera_access, preferred_camera

            if not ensure_camera_access():
                raise HandCameraError(
                    "Camera access is off. Allow it in System Settings → Privacy → Camera."
                )
            if self._camera_index is None:
                index, name = preferred_camera()
        log.info("hand gestures using %s (#%d)", name, index)
        model = ensure_model(self._cache_dir)
        import cv2
        from mediapipe.tasks.python import BaseOptions, vision

        capture = cv2.VideoCapture(index)
        if not capture.isOpened():
            raise HandCameraError("Couldn't open the camera. Is another app using it?")
        capture.set(cv2.CAP_PROP_FRAME_WIDTH, FRAME_W)
        capture.set(cv2.CAP_PROP_FRAME_HEIGHT, FRAME_H)
        options = vision.HandLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(model)),
            running_mode=vision.RunningMode.VIDEO,
            num_hands=1,
        )
        return capture, vision.HandLandmarker.create_from_options(options)

    def _loop(self, capture: Any, landmarker: Any) -> None:
        import cv2
        import mediapipe as mp

        failures = 0
        started = time.monotonic()
        while not self._stop.is_set():
            tick = time.monotonic()
            ok, frame = capture.read()
            if not ok:
                failures += 1
                if failures > OPEN_FAILURES_MAX:
                    raise HandCameraError("The camera stopped sending pictures.")
                self._stop.wait(0.2)
                continue
            failures = 0
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
            result = landmarker.detect_for_video(image, int((tick - started) * 1000))
            del frame, rgb, image  # frames never outlive this iteration
            hands = result.hand_landmarks
            self._on_hand([(p.x, p.y) for p in hands[0]] if hands else None)
            self._stop.wait(max(0.0, FRAME_INTERVAL_S - (time.monotonic() - tick)))
