"""Screen capture on Windows via GDI (no permission needed; CI-tested only).

Synchronous; call from a worker thread. BitBlt never includes the mouse
cursor, so cursor movement never counts as a change. Scaling and JPEG
encoding use Qt's QImage, which is safe off the GUI thread.
"""

from __future__ import annotations

import ctypes
import logging
import sys

import numpy as np
import psutil

from shilex.platform.base import ScreenFrame

log = logging.getLogger(__name__)

THUMB_W, THUMB_H = 128, 72
_SRCCOPY, _CAPTUREBLT = 0x00CC0020, 0x40000000
_SM_CX, _SM_CY = 0, 1  # primary display size


class _BitmapInfoHeader(ctypes.Structure):
    _fields_ = [
        ("biSize", ctypes.c_uint32), ("biWidth", ctypes.c_int32),
        ("biHeight", ctypes.c_int32), ("biPlanes", ctypes.c_uint16),
        ("biBitCount", ctypes.c_uint16), ("biCompression", ctypes.c_uint32),
        ("biSizeImage", ctypes.c_uint32), ("biXPelsPerMeter", ctypes.c_int32),
        ("biYPelsPerMeter", ctypes.c_int32), ("biClrUsed", ctypes.c_uint32),
        ("biClrImportant", ctypes.c_uint32),
    ]  # fmt: skip


def _grab_primary() -> tuple[np.ndarray, tuple[int, int]] | None:
    """BGRA pixels of the primary display (top-down) and its width/height."""
    if sys.platform != "win32":
        return None
    user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
    width, height = user32.GetSystemMetrics(_SM_CX), user32.GetSystemMetrics(_SM_CY)
    if width <= 0 or height <= 0:
        return None
    screen_dc = user32.GetDC(None)
    mem_dc = gdi32.CreateCompatibleDC(screen_dc)
    bitmap = gdi32.CreateCompatibleBitmap(screen_dc, width, height)
    try:
        gdi32.SelectObject(mem_dc, bitmap)
        if not gdi32.BitBlt(mem_dc, 0, 0, width, height, screen_dc, 0, 0, _SRCCOPY | _CAPTUREBLT):
            return None
        header = _BitmapInfoHeader(
            ctypes.sizeof(_BitmapInfoHeader), width, -height, 1, 32, 0, 0, 0, 0, 0, 0
        )  # negative height: rows top to bottom
        buffer = ctypes.create_string_buffer(width * height * 4)
        if not gdi32.GetDIBits(mem_dc, bitmap, 0, height, buffer, ctypes.byref(header), 0):
            return None
        pixels = np.frombuffer(buffer.raw, dtype=np.uint8).reshape(height, width, 4)
        return pixels, (width, height)
    finally:
        gdi32.DeleteObject(bitmap)
        gdi32.DeleteDC(mem_dc)
        user32.ReleaseDC(None, screen_dc)


def encode_frame(pixels: np.ndarray, max_width: int, quality: float) -> ScreenFrame | None:
    """BGRA pixels -> downscaled JPEG plus a small grayscale thumbnail."""
    from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
    from PySide6.QtGui import QImage

    height, width = pixels.shape[:2]
    data = np.ascontiguousarray(pixels)
    image = QImage(data.data, width, height, width * 4, QImage.Format.Format_RGB32)
    scale = min(1.0, max_width / max(width, 1))
    out_w, out_h = max(1, int(width * scale)), max(1, int(height * scale))
    smooth = Qt.TransformationMode.SmoothTransformation
    scaled = image.scaled(out_w, out_h, Qt.AspectRatioMode.IgnoreAspectRatio, smooth)
    raw = QByteArray()
    buffer = QBuffer(raw)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    # Qt's runtime wants the format as str (its type hints say bytes).
    saved = scaled.save(buffer, "JPG", int(quality * 100))  # type: ignore[call-overload]
    if not saved:
        return None
    thumb = image.scaled(THUMB_W, THUMB_H, Qt.AspectRatioMode.IgnoreAspectRatio, smooth)
    gray = thumb.convertToFormat(QImage.Format.Format_Grayscale8)
    row = gray.bytesPerLine()
    flat = np.frombuffer(bytes(gray.constBits()), dtype=np.uint8)
    thumb_px = flat.reshape(THUMB_H, row)[:, :THUMB_W].copy()
    return ScreenFrame(
        jpeg=bytes(raw.data()),
        thumbnail=thumb_px,
        width=out_w,
        height=out_h,
        bounds=(0.0, 0.0, float(width), float(height)),
    )


def foreground_pid() -> int | None:
    if sys.platform != "win32":
        return None
    user32 = ctypes.windll.user32
    window = user32.GetForegroundWindow()
    if not window:
        return None
    pid = ctypes.c_ulong()
    user32.GetWindowThreadProcessId(window, ctypes.byref(pid))
    return int(pid.value) or None


class WindowsScreenCapture:
    def permitted(self) -> bool:
        return True  # Windows has no screen-recording permission for desktop apps

    def request_permission(self) -> bool:
        return True

    def frontmost_app(self) -> str:
        pid = foreground_pid()
        if pid is None:
            return ""
        try:
            return str(psutil.Process(pid).name()).lower()  # e.g. "chrome.exe"
        except psutil.Error:
            return ""

    def capture(self, max_width: int = 1280, quality: float = 0.7) -> ScreenFrame | None:
        try:
            grabbed = _grab_primary()
        except OSError:
            log.warning("screen capture failed", exc_info=True)
            return None
        return encode_frame(grabbed[0], max_width, quality) if grabbed else None
