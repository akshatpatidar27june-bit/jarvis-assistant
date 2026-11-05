"""COM set-up for worker threads (Windows audio APIs via comtypes/pycaw).

Each thread initialises COM once and keeps it for its whole life. Calling
CoUninitialize while comtypes objects still exist makes their later clean-up
(garbage collection, possibly on another thread) crash the process.
"""

from __future__ import annotations

import threading

_state = threading.local()


def ensure_com() -> None:
    if getattr(_state, "ready", False):
        return
    import comtypes

    comtypes.CoInitialize()
    _state.ready = True
