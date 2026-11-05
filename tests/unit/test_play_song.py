import dataclasses

import httpx
import pytest

import shilex.integrations.google.youtube_tools as yt_tools
from shilex.integrations.google.auth import SCOPE_YOUTUBE
from shilex.integrations.google.youtube import YouTubeSearch
from shilex.integrations.google.youtube_tools import youtube_tools
from shilex.platform.base import AppInfo, MediaPlayer
from shilex.tools.executor import Completed, ToolCall
from tests.fakes.platform import FakeOS, fake_platform
from tests.fakes.tools import make_harness


class Auth:
    def __init__(self, scopes=frozenset({SCOPE_YOUTUBE})):
        self.scopes = scopes

    def is_connected(self):
        return True

    def granted_scopes(self):
        return self.scopes

    async def access_token(self):
        return "ya29.test"


def api(status=200, items=None, reason=""):
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(dict(request.url.params))
        if status != 200:
            return httpx.Response(status, json={"error": {"errors": [{"reason": reason}]}})
        if request.url.params.get("videoCategoryId") == "10" and items is None:
            return httpx.Response(200, json={"items": []})
        songs = [("abc123", "Wahi Abhimanyu Hu Mai", "Ravan"), ("def456", "Duvidha", "Lucke")]
        default = [
            {"id": {"videoId": v}, "snippet": {"title": t, "channelTitle": c}} for v, t, c in songs
        ]
        return httpx.Response(200, json={"items": items or default})

    return httpx.AsyncClient(transport=httpx.MockTransport(handler)), calls


class Media:
    def __init__(self, playing):
        self.playing = playing

    def players(self):
        return (
            [MediaPlayer("YT Music", "com.apple.Safari.WebApp.X", 1, True)] if self.playing else []
        )

    def anything_playing(self):
        return self.playing

    def command(self, action, player):
        pass


@pytest.fixture(autouse=True)
def fast(monkeypatch):
    monkeypatch.setattr(yt_tools, "PLAY_CHECK_S", 0.05)


def harness(http, playing=True, scopes=frozenset({SCOPE_YOUTUBE})):
    os = FakeOS(installed=[AppInfo("YT Music", "com.apple.Safari.WebApp.X", "/Apps/YT Music.app")])
    services, os = fake_platform(os)
    services = dataclasses.replace(services, media=Media(playing))
    search = YouTubeSearch(Auth(scopes), http)
    return make_harness(*youtube_tools(search), platform=services), os


async def run(h, query):
    out = await h.executor.execute(ToolCall("play_song", {"query": query}))
    assert isinstance(out, Completed)
    return out.result


async def test_finds_the_song_and_plays_it_in_the_yt_music_app():
    http, calls = api()
    h, os = harness(http)
    result = await run(h, "wahi arjun hoon main")
    assert (
        result.ok and "Wahi Abhimanyu Hu Mai" in result.message and "in YT Music" in result.message
    )
    assert os.opened_urls == ["YT Music: https://music.youtube.com/watch?v=abc123"]
    assert calls[0]["videoCategoryId"] == "10" and "videoCategoryId" not in calls[1]  # fallback
    assert result.data["other_results"] == ["Duvidha · Lucke"]


async def test_says_so_when_it_cant_confirm_playback():
    http, _ = api()
    h, _ = harness(http, playing=False)
    result = await run(h, "duvidha")
    assert result.ok and "couldn't confirm" in result.message


async def test_missing_youtube_permission_is_explained():
    http, calls = api()
    h, os = harness(http, scopes=frozenset())
    result = await run(h, "kesariya")
    assert not result.ok and "Reconnect" in result.message and calls == [] and os.opened_urls == []


async def test_disabled_api_is_explained():
    http, _ = api(status=403, reason="accessNotConfigured")
    h, _ = harness(http)
    result = await run(h, "kesariya")
    assert not result.ok and "YouTube Data API v3" in result.message
