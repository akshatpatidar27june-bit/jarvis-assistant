"""Music and video playback on macOS.

* Which apps are making sound comes from Core Audio's per-process list
  (macOS 14+), so browsers, PWAs and players all count without any setup.
* Spotify and Apple Music report the track and take commands over AppleScript.
* Everything else gets the system media keys (they go to the app macOS shows
  under "Now Playing") and its window title as a track hint.

Synchronous; call from a worker thread.
"""

from __future__ import annotations

import ctypes
import ctypes.util
import logging
import os
import struct
import subprocess
from functools import cache
from typing import Any

import psutil

from shilex.platform.base import MediaAction, MediaPlayer

log = logging.getLogger(__name__)

# AppleScript-capable players: bundle id -> application name.
SCRIPTABLE = {"com.spotify.client": "Spotify", "com.apple.Music": "Music"}
# NX_KEYTYPE_* media keys.
_KEYS = {MediaAction.PLAY: 16, MediaAction.PAUSE: 16, MediaAction.NEXT: 17,
         MediaAction.PREVIOUS: 18}  # fmt: skip
_VERBS = {MediaAction.PLAY: "play", MediaAction.PAUSE: "pause",
          MediaAction.NEXT: "next track", MediaAction.PREVIOUS: "previous track"}  # fmt: skip
_TITLE_HINTS = ("youtube music", "youtube", "spotify", "jiosaavn", "gaana", "wynk", "soundcloud")
_SYSTEM_OBJECT = 1


class _Address(ctypes.Structure):
    _fields_ = [("selector", ctypes.c_uint32), ("scope", ctypes.c_uint32),
                ("element", ctypes.c_uint32)]  # fmt: skip


def _fourcc(code: str) -> int:
    return int(struct.unpack(">I", code.encode())[0])


@cache
def _coreaudio() -> Any:
    lib = ctypes.CDLL(ctypes.util.find_library("CoreAudio"))
    ptr = ctypes.POINTER
    lib.AudioObjectGetPropertyDataSize.argtypes = [
        ctypes.c_uint32,
        ptr(_Address),
        ctypes.c_uint32,
        ctypes.c_void_p,
        ptr(ctypes.c_uint32),
    ]
    lib.AudioObjectGetPropertyData.argtypes = [
        ctypes.c_uint32, ptr(_Address), ctypes.c_uint32, ctypes.c_void_p,
        ptr(ctypes.c_uint32), ctypes.c_void_p,
    ]  # fmt: skip
    lib.AudioObjectSetPropertyData.argtypes = [
        ctypes.c_uint32, ptr(_Address), ctypes.c_uint32, ctypes.c_void_p,
        ctypes.c_uint32, ctypes.c_void_p,
    ]  # fmt: skip
    return lib


def _get(obj: int, selector: str, buffer: Any) -> bool:
    address = _Address(_fourcc(selector), _fourcc("glob"), 0)
    size = ctypes.c_uint32(ctypes.sizeof(buffer))
    status = _coreaudio().AudioObjectGetPropertyData(
        obj, ctypes.byref(address), 0, None, ctypes.byref(size), ctypes.byref(buffer)
    )
    return int(status) == 0


def sounding_pids() -> set[int]:
    """PIDs of processes currently sending audio to an output device."""
    lib = _coreaudio()
    address = _Address(_fourcc("prs#"), _fourcc("glob"), 0)
    size = ctypes.c_uint32(0)
    if lib.AudioObjectGetPropertyDataSize(
        _SYSTEM_OBJECT, ctypes.byref(address), 0, None, ctypes.byref(size)
    ):
        return set()
    objects = (ctypes.c_uint32 * (size.value // 4))()
    if lib.AudioObjectGetPropertyData(
        _SYSTEM_OBJECT, ctypes.byref(address), 0, None, ctypes.byref(size), objects
    ):
        return set()
    pids: set[int] = set()
    for obj in objects:
        running, pid = ctypes.c_uint32(), ctypes.c_int32()
        if _get(obj, "piro", running) and running.value and _get(obj, "ppid", pid):
            pids.add(pid.value)
    return pids


def _regular_apps() -> dict[int, tuple[str, str]]:
    """pid -> (name, bundle id) for apps with a Dock icon."""
    from AppKit import NSWorkspace

    apps: dict[int, tuple[str, str]] = {}
    for app in NSWorkspace.sharedWorkspace().runningApplications():
        if app.activationPolicy() == 0:
            apps[int(app.processIdentifier())] = (
                str(app.localizedName() or ""),
                str(app.bundleIdentifier() or ""),
            )
    return apps


@cache
def _responsible() -> Any:
    fn = getattr(ctypes.CDLL("/usr/lib/libSystem.B.dylib"),
                 "responsibility_get_pid_responsible_for_pid", None)  # fmt: skip
    if fn is not None:
        fn.restype, fn.argtypes = ctypes.c_int, [ctypes.c_int]
    return fn


def _owning_app(pid: int, apps: dict[int, tuple[str, str]]) -> int | None:
    """Walk up from a helper process (e.g. a browser's audio service) to its app.
    WebKit helpers (Safari, web apps added to the Dock) are XPC services whose
    parent is launchd, so ask macOS which app is responsible for them first."""
    own = os.getpid()
    responsible = _responsible()
    if responsible is not None and pid != own:
        owner = int(responsible(pid))
        if owner in apps and owner != own:
            return owner
    for _ in range(6):
        if pid == own or pid <= 1:
            return None  # our own voice, or a system daemon
        if pid in apps:
            return pid
        try:
            pid = psutil.Process(pid).ppid()
        except psutil.Error:
            return None
    return None


def _osascript(script: str) -> str:
    done = subprocess.run(
        ["osascript", "-e", script], capture_output=True, text=True, timeout=5, check=False
    )
    return done.stdout.strip() if done.returncode == 0 else ""


def _script_state(app: str) -> tuple[bool, str, str]:
    out = _osascript(
        f'tell application "{app}"\n'
        "set s to player state as text\n"
        "try\nreturn s & linefeed & (name of current track) & linefeed & "
        "(artist of current track)\n"
        "on error\nreturn s\nend try\nend tell"
    )
    parts = [*out.split("\n"), "", "", ""][:3]
    return parts[0] == "playing", parts[1], parts[2]


def _window_titles(pid: int) -> list[str]:
    """Via Accessibility first; window-server names need Screen Recording."""
    from shilex.platform.macos import ax

    titles = [
        str(ax.attr(w, "AXTitle") or "") for w in ax.attr(ax.app_element(pid), "AXWindows") or []
    ]
    if not any(titles):
        import Quartz

        windows = Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionAll, 0) or []
        titles = [
            str(w.get("kCGWindowName") or "")
            for w in windows
            if w.get("kCGWindowOwnerPID") == pid and w.get("kCGWindowLayer") == 0
        ]
    return [t for t in titles if t]


def _window_title(pid: int) -> str:
    titles = _window_titles(pid)
    for hint in _TITLE_HINTS:
        for title in titles:
            if hint in title.lower():
                return title
    return titles[0] if titles else ""


def _media_key(key: int) -> None:
    import Quartz
    from AppKit import NSEvent

    for flags in (0xA00, 0xB00):  # key down, key up
        event = NSEvent.otherEventWithType_location_modifierFlags_timestamp_windowNumber_context_subtype_data1_data2_(  # noqa: E501
            14, (0, 0), flags, 0, 0, None, 8, (key << 16) | flags, -1
        )
        Quartz.CGEventPost(Quartz.kCGHIDEventTap, event.CGEvent())


_MEDIA_PREFIXES = (
    "com.apple.Safari", "com.google.Chrome", "org.mozilla.firefox", "company.thebrowser.",
    "com.brave.Browser", "com.microsoft.edgemac", "com.operasoftware.", "com.vivaldi.",
    "com.spotify.client", "com.apple.Music", "com.apple.TV", "com.apple.podcasts",
    "com.apple.QuickTimePlayerX", "org.videolan.vlc", "com.colliderli.iina",
    "com.amazon.music", "com.tidal.desktop", "com.deezer.", "com.soundcloud.",
)  # fmt: skip


def is_media_app(bundle_id: str) -> bool:
    """Browsers (incl. web apps saved to the Dock) and music/video players."""
    return bundle_id.startswith(_MEDIA_PREFIXES)


class MacMediaControl:
    def anything_playing(self) -> bool:
        """Music or video from a media app or browser (not calls, games, other copies of
        this app or apps that just keep a silent audio channel open)."""
        apps = _regular_apps()
        owners = {_owning_app(pid, apps) for pid in sounding_pids()} - {None}
        return any(is_media_app(apps[pid][1]) for pid in owners if pid is not None)

    def players(self) -> list[MediaPlayer]:
        apps = _regular_apps()
        sounding = {_owning_app(pid, apps) for pid in sounding_pids()} - {None}
        result: list[MediaPlayer] = []
        for pid, (name, bundle) in apps.items():
            if bundle in SCRIPTABLE:
                playing, title, artist = _script_state(SCRIPTABLE[bundle])
                result.append(MediaPlayer(name, bundle, pid, playing, title, artist, direct=True))
            elif pid in sounding:
                result.append(MediaPlayer(name, bundle, pid, True, window_title=_window_title(pid)))
        result.sort(key=lambda p: not p.playing)
        return result

    def command(self, action: MediaAction, player: MediaPlayer | None) -> None:
        if player is not None and player.direct and player.bundle_id in SCRIPTABLE:
            verb = _VERBS[action]
            _osascript(f'tell application "{SCRIPTABLE[player.bundle_id]}" to {verb}')
            return
        log.info("media key %s", action.value)
        _media_key(_KEYS[action])
