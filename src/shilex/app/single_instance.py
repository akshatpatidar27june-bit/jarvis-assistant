"""Only one JARVIS at a time per user.

Two copies (say the Mac app and a terminal run) would both listen to the mic,
both answer, and each would hear the other's voice as music. The first copy
holds an exclusive lock on a file in the data folder; a second copy brings
the first to the front instead and quits.
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path
from typing import IO

log = logging.getLogger(__name__)


class AlreadyRunning(Exception):
    def __init__(self, pid: int | None) -> None:
        super().__init__(f"already running (pid {pid})")
        self.pid = pid


def _lock(handle: IO[str]) -> None:
    """Exclusive, non-blocking; raises OSError when another copy holds it."""
    if sys.platform == "win32":
        import msvcrt

        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl

        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)


def acquire(data_dir: Path) -> IO[str]:
    """Hold the lock for the life of the process (keep the returned file open)."""
    data_dir.mkdir(parents=True, exist_ok=True)
    handle = (data_dir / "instance.lock").open("a+", encoding="utf-8")
    pid_file = data_dir / "instance.pid"  # separate: Windows can't read a locked file
    try:
        _lock(handle)
    except OSError:
        handle.close()
        try:
            text = pid_file.read_text(encoding="utf-8").strip()
        except OSError:
            text = ""
        raise AlreadyRunning(int(text) if text.isdigit() else None) from None
    pid_file.write_text(str(os.getpid()), encoding="utf-8")
    return handle


def bring_to_front(pid: int | None) -> str:
    """Activate the copy that's already running; returns what to tell the user."""
    if pid is None:
        return "JARVIS is already running."
    if sys.platform == "win32":
        return _bring_to_front_windows(pid)
    if sys.platform != "darwin":
        return f"JARVIS is already running (process {pid})."
    try:
        from AppKit import NSApplicationActivateAllWindows, NSRunningApplication

        app = NSRunningApplication.runningApplicationWithProcessIdentifier_(pid)
        if app is not None:
            app.activateWithOptions_(NSApplicationActivateAllWindows)
    except Exception:
        log.debug("could not activate the running copy", exc_info=True)
    return "JARVIS is already running; switching to it."


def _bring_to_front_windows(pid: int) -> str:
    import psutil

    from shilex.platform.windows import input as win_input

    try:
        name = psutil.Process(pid).name()
    except psutil.Error:
        name = "unknown"
    window = win_input.main_window(pid)
    if window:
        win_input.bring_to_front(window)
        return "JARVIS is already running; switching to it."
    return (
        f"JARVIS is already running in the background ({name}, process {pid}), with no "
        "window open. Click its icon near the clock (^ if hidden), or stop it with: "
        f"Stop-Process -Id {pid}"
    )
