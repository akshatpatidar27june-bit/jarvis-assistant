"""Volume, URL and system-status tools."""

from __future__ import annotations

import re
from enum import StrEnum
from typing import cast
from urllib.parse import urlparse

from pydantic import BaseModel, Field, field_validator

from shilex.platform.base import PlatformServices
from shilex.safety.risk import Permission, RiskLevel
from shilex.tools.context import ToolContext
from shilex.tools.spec import ToolResult, ToolSpec


def _platform(ctx: ToolContext) -> PlatformServices:
    return cast(PlatformServices, ctx.platform)


# -- volume ------------------------------------------------------------------


class VolumeAction(StrEnum):
    SET = "set"
    UP = "up"
    DOWN = "down"
    MUTE = "mute"
    UNMUTE = "unmute"


class VolumeArgs(BaseModel):
    action: VolumeAction = Field(description="What to do with the output volume.")
    amount: int | None = Field(
        default=None,
        ge=0,
        le=100,
        description="For 'set': target percent. For 'up'/'down': step in percent "
        "(default 10; 'thoda' ≈ 10, 'bahut' ≈ 25).",
    )


async def _volume(args: VolumeArgs, ctx: ToolContext) -> ToolResult:
    volume = _platform(ctx).volume
    with ctx.reporter.step("Adjust volume"):
        current = await volume.get()
        if args.action is VolumeAction.MUTE:
            await volume.set_muted(True)
        elif args.action is VolumeAction.UNMUTE:
            await volume.set_muted(False)
        else:
            if args.action is VolumeAction.SET:
                if args.amount is None:
                    return ToolResult.failure("needs_clarification", "What volume level?")
                target = args.amount
            else:
                step = args.amount if args.amount is not None else 10
                sign = 1 if args.action is VolumeAction.UP else -1
                target = current.level + sign * step
            await volume.set_level(max(0, min(100, target)))
        after = await volume.get()
    state = "muted" if after.muted else f"{after.level}%"
    return ToolResult.success(f"Volume is {state}.", level=after.level, muted=after.muted)


# -- open url ------------------------------------------------------------------


_SCHEME = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.\-]*:")
_HOST_PORT = re.compile(r"^[^:/\s]+:\d+(?:/|$)")


class UrlArgs(BaseModel):
    url: str = Field(max_length=2048, description="Full http(s) URL to open in the browser.")

    @field_validator("url")
    @classmethod
    def _http_only(cls, value: str) -> str:
        value = value.strip()
        has_scheme = _SCHEME.match(value) and not _HOST_PORT.match(value)
        if not has_scheme:
            value = f"https://{value}"
        parsed = urlparse(value)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            raise ValueError("only http(s) web addresses can be opened")
        return value


async def _open_url(args: UrlArgs, ctx: ToolContext) -> ToolResult:
    with ctx.reporter.step("Open in browser"):
        await _platform(ctx).urls.open(args.url)
    return ToolResult.success(f"Opened {urlparse(args.url).netloc}.")


# -- system status -------------------------------------------------------------


class NoArgs(BaseModel):
    pass


async def _status(_: NoArgs, ctx: ToolContext) -> ToolResult:
    snap = _platform(ctx).system.snapshot()
    parts = [f"CPU {snap.cpu_percent:.0f}%", f"memory {snap.memory_percent:.0f}%"]
    if snap.battery_percent is not None:
        charging = ", charging" if snap.on_ac_power else ""
        parts.append(f"battery {snap.battery_percent:.0f}%{charging}")
    parts.append("online" if snap.network_up else "offline")
    return ToolResult.success(
        ", ".join(parts),
        cpu_percent=snap.cpu_percent,
        memory_percent=snap.memory_percent,
        battery_percent=snap.battery_percent,
        on_ac_power=snap.on_ac_power,
        network_up=snap.network_up,
    )


def system_tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            id="system.volume",
            model_name="control_volume",
            display_name="Change volume",
            description="Set, raise, lower, mute or unmute the computer's output volume.",
            input_model=VolumeArgs,
            handler=_volume,
            risk=RiskLevel.LOCAL_CHANGE,
            permissions=frozenset({Permission.AUDIO_VOLUME}),
            timeout_s=5,
        ),
        ToolSpec(
            id="browser.open_url",
            model_name="open_url",
            display_name="Open web page",
            description="Open a web address in the user's default browser.",
            input_model=UrlArgs,
            handler=_open_url,
            risk=RiskLevel.LOCAL_CHANGE,
            permissions=frozenset({Permission.BROWSER_OPEN}),
            timeout_s=10,
        ),
        ToolSpec(
            id="system.status",
            model_name="get_system_status",
            display_name="Check system status",
            description="Current CPU, memory, battery and network status of this computer.",
            input_model=NoArgs,
            handler=_status,
            risk=RiskLevel.READ_ONLY,
            permissions=frozenset({Permission.SYSTEM_INFO}),
            timeout_s=5,
        ),
    ]
