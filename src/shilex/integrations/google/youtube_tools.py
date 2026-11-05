"""play_song: find a song on YouTube and start it in YT Music (or the browser)."""

from __future__ import annotations

import asyncio
from typing import cast
from urllib.parse import quote_plus

from pydantic import BaseModel, Field

from shilex.core.errors import ShilexError
from shilex.integrations.google.youtube import YouTubeSearch
from shilex.platform.app_matching import MatchKind, match_app
from shilex.platform.base import AppInfo, PlatformServices
from shilex.safety.risk import Permission, RiskLevel
from shilex.tools.context import ToolContext
from shilex.tools.spec import ToolResult, ToolSpec

MUSIC_APPS = ("YT Music", "YouTube Music")
SEARCH_URL = "https://music.youtube.com/search?q="
PLAY_CHECK_S = 12.0


class PlaySongArgs(BaseModel):
    query: str = Field(
        min_length=1,
        max_length=150,
        description="The song as the user said it, plus the artist if mentioned, e.g. "
        "'wahi abhimanyu hoon main', 'kesariya arijit singh'.",
    )


async def _music_app(platform: PlatformServices) -> AppInfo | None:
    installed = await platform.apps.installed()
    for name in MUSIC_APPS:
        found = match_app(name, installed)
        if found.kind is MatchKind.FOUND and found.best is not None:
            return found.best
    return None


async def _started(platform: PlatformServices) -> str:
    """Name of the app that is now playing, or '' if nothing started in time."""
    if platform.media is None:
        return ""
    media = platform.media
    loop = asyncio.get_running_loop()
    deadline = loop.time() + PLAY_CHECK_S
    while loop.time() < deadline:
        players = await asyncio.to_thread(media.players)
        playing = [p for p in players if p.playing]
        if playing:
            return playing[0].app_name
        await asyncio.sleep(1.0)
    return ""


def search_url(query: str) -> str:
    return SEARCH_URL + quote_plus(query)


def youtube_tools(search: YouTubeSearch) -> list[ToolSpec]:
    async def play(args: PlaySongArgs, ctx: ToolContext) -> ToolResult:
        platform = cast(PlatformServices, ctx.platform)
        if not search.signed_in():  # no Google sign-in: the user picks from the search
            app = await _music_app(platform)
            with ctx.reporter.step(f"Search in {app.name if app else 'browser'}"):
                await platform.urls.open(search_url(args.query), app)
            return ToolResult.success(
                f"Opened a YouTube Music search for “{args.query}”. It isn't playing yet: "
                "the user picks the song."
            )
        problem = search.problem()
        if problem:
            return ToolResult.failure("permission_needed", f"Can't search YouTube: {problem}")
        with ctx.reporter.step("Find song"):
            try:
                videos = await search.songs(args.query)
            except ShilexError as exc:
                return ToolResult.failure("search_failed", exc.user_message)
            if not videos:
                return ToolResult.failure("not_found", f"No song found for “{args.query}”.")
            top = videos[0]
            ctx.reporter.note(f"{top.title} · {top.channel}")
        app = await _music_app(platform)
        with ctx.reporter.step(f"Open in {app.name if app else 'browser'}"):
            await platform.urls.open(top.music_url, app)
        with ctx.reporter.step("Check it's playing"):
            player = await _started(platform)
        others = [f"{v.title} · {v.channel}" for v in videos[1:4]]
        if player:
            return ToolResult.success(
                f"Playing “{top.title}” ({top.channel}) in {player}.",
                title=top.title,
                channel=top.channel,
                other_results=others,
            )
        return ToolResult.success(
            f"Opened “{top.title}” ({top.channel}) in {app.name if app else 'the browser'}, "
            "but I couldn't confirm it's playing yet. Ask the user if it started; if not, "
            "use media_control play.",
            title=top.title,
            other_results=others,
        )

    return [
        ToolSpec(
            id="media.play_song",
            model_name="play_song",
            display_name="Play song",
            description="Play a specific song, artist or album the user names: finds it on "
            "YouTube and starts it in the YT Music app (or the browser). Use this instead of "
            "opening a search page or clicking. If the wrong song plays, call again with a "
            "more specific query (add the artist or film).",
            input_model=PlaySongArgs,
            handler=play,
            risk=RiskLevel.LOCAL_CHANGE,
            permissions=frozenset({Permission.NETWORK, Permission.MEDIA_CONTROL}),
            timeout_s=40,
        )
    ]
