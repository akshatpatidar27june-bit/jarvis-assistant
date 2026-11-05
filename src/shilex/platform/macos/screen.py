"""Screen capture on macOS via Quartz (needs the Screen Recording permission).

Synchronous; call from a worker thread. The mouse cursor is not part of
CGDisplayCreateImage output, so cursor movement never counts as a change.
"""

from __future__ import annotations

import logging
from typing import Any

import numpy as np

from shilex.platform.base import ScreenFrame

log = logging.getLogger(__name__)

THUMB_W, THUMB_H = 128, 72


class MacScreenCapture:
    def permitted(self) -> bool:
        import Quartz

        return bool(Quartz.CGPreflightScreenCaptureAccess())

    def request_permission(self) -> bool:
        """Shows the system prompt once; afterwards the user must use System Settings."""
        import Quartz

        return bool(Quartz.CGRequestScreenCaptureAccess())

    def frontmost_app(self) -> str:
        from AppKit import NSWorkspace

        app = NSWorkspace.sharedWorkspace().frontmostApplication()
        return str(app.bundleIdentifier() or "") if app is not None else ""

    def capture(self, max_width: int = 1280, quality: float = 0.7) -> ScreenFrame | None:
        import Quartz

        display = Quartz.CGMainDisplayID()
        image = Quartz.CGDisplayCreateImage(display)
        if image is None:
            return None
        width, height = Quartz.CGImageGetWidth(image), Quartz.CGImageGetHeight(image)
        scale = min(1.0, max_width / max(width, 1))
        out_w, out_h = max(1, int(width * scale)), max(1, int(height * scale))
        scaled = _resize(image, out_w, out_h, gray=False)
        jpeg = _encode_jpeg(scaled, quality)
        thumb = _gray_pixels(image, THUMB_W, THUMB_H)
        if jpeg is None or thumb is None:
            return None
        rect = Quartz.CGDisplayBounds(display)
        bounds = (rect.origin.x, rect.origin.y, rect.size.width, rect.size.height)
        return ScreenFrame(jpeg=jpeg, thumbnail=thumb, width=out_w, height=out_h, bounds=bounds)


def _resize(image: Any, width: int, height: int, gray: bool) -> Any:
    import Quartz

    if gray:
        space = Quartz.CGColorSpaceCreateDeviceGray()
        ctx = Quartz.CGBitmapContextCreate(None, width, height, 8, width, space, 0)
    else:
        space = Quartz.CGColorSpaceCreateDeviceRGB()
        ctx = Quartz.CGBitmapContextCreate(
            None, width, height, 8, width * 4, space, Quartz.kCGImageAlphaNoneSkipLast
        )
    Quartz.CGContextSetInterpolationQuality(ctx, Quartz.kCGInterpolationMedium)
    Quartz.CGContextDrawImage(ctx, Quartz.CGRectMake(0, 0, width, height), image)
    return ctx


def _encode_jpeg(ctx: Any, quality: float) -> bytes | None:
    import Quartz
    from Foundation import NSMutableData

    image = Quartz.CGBitmapContextCreateImage(ctx)
    data = NSMutableData.data()
    dest = Quartz.CGImageDestinationCreateWithData(data, "public.jpeg", 1, None)
    if dest is None or image is None:
        return None
    Quartz.CGImageDestinationAddImage(
        dest, image, {Quartz.kCGImageDestinationLossyCompressionQuality: quality}
    )
    if not Quartz.CGImageDestinationFinalize(dest):
        return None
    return bytes(data)


def _gray_pixels(image: Any, width: int, height: int) -> np.ndarray | None:
    import Quartz

    ctx = _resize(image, width, height, gray=True)
    raw = Quartz.CGBitmapContextGetData(ctx)
    if raw is None:
        return None
    buffer = raw.as_buffer(width * height)
    return np.frombuffer(bytes(buffer), dtype=np.uint8).reshape(height, width).copy()
