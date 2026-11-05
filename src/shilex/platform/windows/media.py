"""Music and video playback on Windows (CI-tested only).

* Which apps are making sound comes from the Windows audio-session list
  (the same one the Volume Mixer shows), via pycaw.
* Commands are the system media keys; Windows sends them to the app shown
  in its media overlay (Spotify, browsers, YT Music…).
* The app's window title is the track hint ("Song - YouTube Music").

Synchronous; call from a worker thread.
"""

from __future__ import annotations

import ctypes
import logging
import os
import sys
from ctypes import wintypes

import psutil

from shilex.platform.base import MediaAction, MediaPlayer
from shilex.platform.windows.com import ensure_com

log = logging.getLogger(__name__)

_VK = {MediaAction.PLAY: 0xB3, MediaAction.PAUSE: 0xB3,  # VK_MEDIA_PLAY_PAUSE
       MediaAction.NEXT: 0xB0, MediaAction.PREVIOUS: 0xB1}  # fmt: skip
_KEYUP, _EXTENDED = 0x0002, 0x0001
_ACTIVE = 1  # AudioSessionStateActive
_TITLE_HINTS = ("youtube music", "youtube", "spotify", "jiosaavn", "gaana", "wynk", "soundcloud")
MEDIA_EXES = frozenset({
    "chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "vivaldi.exe",
    "arc.exe", "spotify.exe", "youtube music.exe", "applemusic.exe", "itunes.exe",
    "vlc.exe", "wmplayer.exe", "microsoft.media.player.exe", "amazon music.exe",
    "tidal.exe", "deezer.exe", "music.ui.exe",
})  # fmt: skip


def is_media_app(exe: str) -> bool:
    """Browsers and music/video players (by executable name)."""
    return exe.lower() in MEDIA_EXES


def _sessions() -> list[tuple[int, bool]]:
    """(pid, actively playing) for every app with an audio session."""
    from pycaw.pycaw import AudioUtilities

    ensure_com()
    try:
        found = []
        for session in AudioUtilities.GetAllSessions():
            pid = int(getattr(session, "ProcessId", 0) or 0)
            if pid > 0:
                found.append((pid, int(getattr(session, "State", 0)) == _ACTIVE))
        return found
    except Exception:  # COMError when there's no audio device: nothing is playing
        log.debug("audio sessions unavailable", exc_info=True)
        return []


def _window_titles() -> dict[int, list[str]]:
    """pid -> titles of its visible top-level windows."""
    titles: dict[int, list[str]] = {}
    if sys.platform != "win32":
        return titles
    user32 = ctypes.windll.user32
    callback_type = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

    def collect(hwnd: int, _: int) -> bool:
        length = user32.GetWindowTextLengthW(hwnd)
        if length and user32.IsWindowVisible(hwnd):
            buffer = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buffer, length + 1)
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            titles.setdefault(int(pid.value), []).append(buffer.value)
        return True

    user32.EnumWindows(callback_type(collect), 0)
    return titles


def _owner(pid: int, titles: dict[int, list[str]]) -> int | None:
    """Browsers play audio from a helper process: walk up to the one with a window."""
    own = os.getpid()
    for _ in range(6):
        if pid in (own, 0, 4):
            return None  # our own voice, or the system
        if pid in titles:
            return pid
        try:
            pid = psutil.Process(pid).ppid()
        except psutil.Error:
            return None
    return None


def best_title(titles: list[str]) -> str:
    for hint in _TITLE_HINTS:
        for title in titles:
            if hint in title.lower():
                return title
    return titles[0] if titles else ""


def _press(vk: int) -> None:
    if sys.platform != "win32":
        return
    user32 = ctypes.windll.user32
    user32.keybd_event(vk, 0, _EXTENDED, 0)
    user32.keybd_event(vk, 0, _EXTENDED | _KEYUP, 0)


class WindowsMediaControl:
    def _apps(self) -> dict[int, bool]:
        """Owning app pid -> playing now, for media apps with an audio session."""
        titles = _window_titles()
        apps: dict[int, bool] = {}
        for pid, active in _sessions():
            owner = _owner(pid, titles)
            if owner is not None:
                apps[owner] = apps.get(owner, False) or active
        return apps

    def anything_playing(self) -> bool:
        return any(playing and self._is_media(pid) for pid, playing in self._apps().items())

    @staticmethod
    def _is_media(pid: int) -> bool:
        try:
            return is_media_app(psutil.Process(pid).name())
        except psutil.Error:
            return False

    def players(self) -> list[MediaPlayer]:
        titles = _window_titles()
        result = []
        for pid, playing in self._apps().items():
            try:
                exe = psutil.Process(pid).name()
            except psutil.Error:
                continue
            if not is_media_app(exe) and not playing:
                continue
            name = exe.removesuffix(".exe").removesuffix(".EXE")
            title = best_title(titles.get(pid, []))
            result.append(MediaPlayer(name, exe.lower(), pid, playing, window_title=title))
        result.sort(key=lambda p: not p.playing)
        return result

    def command(self, action: MediaAction, player: MediaPlayer | None) -> None:
        log.info("media key %s", action.value)
        _press(_VK[action])
