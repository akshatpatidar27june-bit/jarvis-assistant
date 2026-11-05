"""Windows backend: portable parts run everywhere; the rest on the Windows CI runner."""

import sys

import numpy as np
import pytest

from shilex.platform.windows import login_item
from shilex.platform.windows.media import best_title, is_media_app
from shilex.platform.windows.screen import THUMB_H, THUMB_W, encode_frame

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="Windows only")


def test_screen_frames_are_scaled_jpegs_with_a_gray_thumbnail(qapp):
    pixels = np.zeros((1080, 1920, 4), dtype=np.uint8)
    pixels[:, :960] = 255  # left half white
    frame = encode_frame(pixels, max_width=1280, quality=0.7)
    assert frame is not None and frame.jpeg[:2] == b"\xff\xd8"  # JPEG
    assert (frame.width, frame.height) == (1280, 720)
    assert frame.thumbnail.shape == (THUMB_H, THUMB_W)
    assert frame.thumbnail[:, 0].mean() > 200 and frame.thumbnail[:, -1].mean() < 50
    assert frame.bounds == (0.0, 0.0, 1920.0, 1080.0)


def test_track_hint_prefers_the_music_window():
    titles = ["Inbox - Gmail", "Kesariya - YouTube Music", "Downloads"]
    assert best_title(titles) == "Kesariya - YouTube Music"
    assert best_title(["Notes"]) == "Notes" and best_title([]) == ""
    assert is_media_app("Spotify.exe") and is_media_app("chrome.exe")
    assert not is_media_app("excel.exe")


def test_open_at_login_only_for_the_installed_app():
    assert not login_item.supported()  # tests run from source, never registered
    assert login_item.set_enabled(True) == "Open at login works in the installed app only."


@windows_only
def test_real_windows_services_answer_without_crashing(qapp):
    from shilex.platform.factory import create_platform_services

    services = create_platform_services()
    assert services.os_name == "windows"
    assert services.screen is not None and services.media is not None
    frame = services.screen.capture(max_width=640)  # may be None on a locked desktop
    assert frame is None or frame.width <= 640
    assert isinstance(services.media.players(), list)
    assert services.guide is not None
    assert [i.id for i in services.guide.items()] == ["microphone"]
