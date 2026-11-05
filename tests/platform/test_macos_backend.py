"""Read-only contract tests against the real macOS backend."""

import sys

import pytest

pytestmark = [pytest.mark.macos, pytest.mark.skipif(sys.platform != "darwin", reason="macOS only")]


async def test_scan_finds_system_apps():
    from shilex.platform.macos.apps import MacAppCatalog

    apps = await MacAppCatalog().installed()
    names = {a.name for a in apps}
    assert "Safari" in names or "Finder" in names or len(apps) > 5
    assert all(a.identifier for a in apps)


async def test_running_apps_listed():
    from shilex.platform.macos.apps import MacAppControl

    running = await MacAppControl().running()
    assert all(r.pid > 0 for r in running)


async def test_volume_readable():
    from shilex.core.errors import PlatformError
    from shilex.platform.macos.system import MacVolumeControl

    try:
        state = await MacVolumeControl().get()
    except PlatformError:
        pytest.skip("no volume-capable output device")
    assert 0 <= state.level <= 100


def test_permissions_probe_does_not_prompt():
    from shilex.platform.macos.system import MacPermissions

    assert set(MacPermissions().describe()) == {"screen_recording", "accessibility"}


def test_only_media_apps_count_as_music():
    from shilex.platform.macos.media import is_media_app

    assert is_media_app("com.apple.Safari.WebApp.ACF79FEC")  # YT Music added to the Dock
    assert is_media_app("com.google.Chrome") and is_media_app("com.spotify.client")
    assert not is_media_app("app.shilex.desktop")  # another copy of JARVIS
    assert not is_media_app("com.anthropic.claudefordesktop")  # a terminal host
    assert not is_media_app("us.zoom.xos") and not is_media_app("")
