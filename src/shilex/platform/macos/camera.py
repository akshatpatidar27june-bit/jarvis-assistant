"""macOS camera permission for hand gestures: ask once, then point to System Settings."""

from __future__ import annotations

import logging
import subprocess
import threading

log = logging.getLogger(__name__)

_SETTINGS = "x-apple.systempreferences:com.apple.preference.security?Privacy_Camera"
_NOT_DETERMINED, _AUTHORIZED = 0, 3
_PROMPT_WAIT_S = 60.0


def preferred_camera() -> tuple[int, str]:
    """(OpenCV index, name) of the Mac's own webcam, skipping virtual cameras like OBS.

    OpenCV's AVFoundation backend numbers cameras in AVCaptureDevice's list order.
    """
    from AVFoundation import AVCaptureDevice, AVMediaTypeVideo

    devices = list(AVCaptureDevice.devicesWithMediaType_(AVMediaTypeVideo))
    names = [str(d.localizedName()) for d in devices]
    for i, device in enumerate(devices):
        if "BuiltIn" in str(device.deviceType()):
            return i, names[i]
    for i, name in enumerate(names):
        if "virtual" not in name.lower():
            return i, name
    return 0, names[0] if names else "camera"


def ensure_camera_access() -> bool:
    """Blocks (worker thread only) until the user answers the first-time prompt."""
    from AVFoundation import AVCaptureDevice, AVMediaTypeVideo

    status = int(AVCaptureDevice.authorizationStatusForMediaType_(AVMediaTypeVideo))
    if status == _AUTHORIZED:
        return True
    if status == _NOT_DETERMINED:
        answered = threading.Event()
        result: list[bool] = []

        def done(granted: bool) -> None:
            result.append(bool(granted))
            answered.set()

        AVCaptureDevice.requestAccessForMediaType_completionHandler_(AVMediaTypeVideo, done)
        answered.wait(_PROMPT_WAIT_S)
        return bool(result and result[0])
    log.info("camera access denied (status %s); opening System Settings", status)
    subprocess.run(["open", _SETTINGS], check=False)
    return False
