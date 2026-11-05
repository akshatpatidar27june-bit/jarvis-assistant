import dataclasses

import pytest

import shilex.tools.builtin.media as media_mod
from shilex.platform.base import MediaAction, MediaPlayer
from shilex.tools.builtin import builtin_tools
from shilex.tools.executor import Completed, ToolCall
from tests.fakes.platform import fake_platform
from tests.fakes.tools import make_harness

SPOTIFY = MediaPlayer(
    "Spotify", "com.spotify.client", 10, False, "Kesariya", "Arijit Singh", direct=True
)
CHROME = MediaPlayer(
    "Google Chrome", "com.google.Chrome", 20, True, window_title="Tum Hi Ho - YouTube Music"
)


class FakeMedia:
    def __init__(self, players):
        self.state = list(players)
        self.commands: list[tuple[MediaAction, str | None]] = []

    def players(self):
        return list(self.state)

    def anything_playing(self):
        return any(p.playing for p in self.state)

    def command(self, action, player):
        self.commands.append((action, player.app_name if player else None))
        if action is MediaAction.PAUSE:
            self.state = [dataclasses.replace(p, playing=False) for p in self.state]


@pytest.fixture(autouse=True)
def fast(monkeypatch):
    monkeypatch.setattr(media_mod, "SETTLE_S", 0.0)


def harness(players):
    services, _ = fake_platform()
    media = FakeMedia(players)
    services = dataclasses.replace(services, media=media)
    return make_harness(*builtin_tools(), platform=services), media


async def run(h, args):
    out = await h.executor.execute(ToolCall("media_control", args))
    assert isinstance(out, Completed), out
    return out.result


async def test_now_playing_lists_tracks_and_window_titles():
    h, _ = harness([CHROME, SPOTIFY])
    result = await run(h, {"action": "now_playing"})
    assert "Tum Hi Ho - YouTube Music" in result.message and "Kesariya" in result.message


async def test_pause_without_app_pauses_whatever_plays():
    h, media = harness([CHROME, SPOTIFY])
    result = await run(h, {"action": "pause"})
    assert media.commands == [(MediaAction.PAUSE, "Google Chrome")]
    assert "Nothing is playing now" in result.message


async def test_pause_when_nothing_plays_does_nothing():
    h, media = harness([SPOTIFY])
    result = await run(h, {"action": "pause"})
    assert result.ok and media.commands == []


async def test_named_app_is_targeted_with_alias():
    h, media = harness([CHROME, SPOTIFY])
    await run(h, {"action": "next", "app": "YT Music"})
    assert media.commands == [(MediaAction.NEXT, "Google Chrome")]
    await run(h, {"action": "play", "app": "spotify"})
    assert media.commands[-1] == (MediaAction.PLAY, "Spotify")


async def test_closed_direct_app_is_reported():
    h, media = harness([CHROME])
    result = await run(h, {"action": "play", "app": "Spotify"})
    assert not result.ok and "isn't open" in result.message and media.commands == []


async def test_play_resumes_with_media_keys_when_nothing_is_known():
    h, media = harness([])
    await run(h, {"action": "play"})
    assert media.commands == [(MediaAction.PLAY, None)]
