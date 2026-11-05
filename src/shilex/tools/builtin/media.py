"""Play, pause and skip music or videos, and say what's playing."""

from __future__ import annotations

import asyncio
from enum import StrEnum
from typing import cast

from pydantic import BaseModel, Field

from shilex.platform.base import MediaAction, MediaControl, MediaPlayer, PlatformServices
from shilex.safety.risk import Permission, RiskLevel
from shilex.tools.context import ToolContext
from shilex.tools.spec import ToolResult, ToolSpec

SETTLE_S = 1.0
# Spoken names -> how the app or its window calls itself.
_ALIASES = {"yt music": "youtube music", "apple music": "music", "yt": "youtube"}
_DIRECT_APPS = {"spotify", "music"}


class MediaCommand(StrEnum):
    NOW_PLAYING = "now_playing"
    PLAY = "play"
    PAUSE = "pause"
    NEXT = "next"
    PREVIOUS = "previous"


class MediaArgs(BaseModel):
    action: MediaCommand = Field(
        description="now_playing = what's playing; play/pause; next/previous track."
    )
    app: str | None = Field(
        default=None,
        max_length=60,
        description="Only if the user named the player, e.g. 'Spotify', 'YT Music'.",
    )


def describe(player: MediaPlayer) -> str:
    if player.title:
        track = f"“{player.title}”" + (f" by {player.artist}" if player.artist else "")
    elif player.window_title:
        track = f"window “{player.window_title}”"
    else:
        track = ""
    state = "playing" if player.playing else "paused"
    return f"{player.app_name} ({state}{': ' + track if track else ''})"


def find_player(players: list[MediaPlayer], app: str) -> MediaPlayer | None:
    wanted = app.strip().lower()
    wanted = _ALIASES.get(wanted, wanted)
    for player in players:
        if wanted in player.app_name.lower() or wanted in player.window_title.lower():
            return player
    return None


def pick_target(
    players: list[MediaPlayer], action: MediaAction, app: str | None
) -> MediaPlayer | str | None:
    """The player to act on; None means 'use the media keys'; a str is an error."""
    if app:
        player = find_player(players, app)
        if player is not None:
            return player
        if _ALIASES.get(app.strip().lower(), app.strip().lower()) in _DIRECT_APPS:
            return f"{app} isn't open. Open it first."
        return None  # browser and web-app players are reached through the media keys
    playing = [p for p in players if p.playing]
    if action is MediaAction.PLAY:
        paused = [p for p in players if not p.playing]
        return paused[0] if len(paused) == 1 and not playing and len(players) == 1 else None
    return playing[0] if playing else None


async def _media(args: MediaArgs, ctx: ToolContext) -> ToolResult:
    platform = cast(PlatformServices, ctx.platform)
    media: MediaControl | None = platform.media
    if media is None:
        return ToolResult.failure("unsupported", "Media control isn't available on this system.")
    players = await asyncio.to_thread(media.players)
    if args.action is MediaCommand.NOW_PLAYING:
        if not players:
            return ToolResult.success("Nothing is playing.")
        return ToolResult.success("; ".join(describe(p) for p in players))

    action = MediaAction(args.action.value)
    playing = [p for p in players if p.playing]
    if action is MediaAction.PAUSE and not playing:
        return ToolResult.success("Nothing is playing, so there's nothing to pause.")
    if action is MediaAction.PLAY and playing and not args.app:
        return ToolResult.success(f"Already playing: {describe(playing[0])}.")
    target = pick_target(players, action, args.app)
    if isinstance(target, str):
        return ToolResult.failure("not_found", target)
    uses_keys = target is None or not target.direct
    if uses_keys and not platform.permissions.is_granted(Permission.ACCESSIBILITY):
        return ToolResult.failure(
            "permission_missing",
            "Media keys need the Accessibility permission (System Settings → Privacy & "
            "Security → Accessibility).",
        )
    with ctx.reporter.step(f"Media: {action.value}"):
        if action is MediaAction.PAUSE and target is None:
            for player in playing:
                await asyncio.to_thread(media.command, action, player)
        else:
            await asyncio.to_thread(media.command, action, target)
        await asyncio.sleep(SETTLE_S)
        after = await asyncio.to_thread(media.players)
    now = [describe(p) for p in after if p.playing]
    summary = f"Now: {'; '.join(now)}." if now else "Nothing is playing now."
    return ToolResult.success(f"Sent {action.value}. {summary}")


def media_tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            id="media.control",
            model_name="media_control",
            display_name="Control music",
            description="Play, pause, next/previous track for music or videos (YT Music, "
            "Spotify, Apple Music, YouTube in a browser), or tell what's playing. Use this "
            "instead of clicking player buttons.",
            input_model=MediaArgs,
            handler=_media,
            risk=RiskLevel.LOCAL_CHANGE,
            permissions=frozenset({Permission.MEDIA_CONTROL}),
            timeout_s=15,
        )
    ]
