"""One-click actions. Most call a tool directly (they work even when the AI is offline);
those with a ``prompt`` ask the assistant instead (e.g. the clipboard helpers)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any


@dataclass(frozen=True)
class QuickAction:
    id: str
    label: str
    tool_id: str
    icon: str
    args: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))
    prompt: str = ""  # sent to the assistant as the user's request instead of a tool call


def _args(**kwargs: Any) -> Mapping[str, Any]:
    return MappingProxyType(kwargs)


QUICK_ACTIONS: tuple[QuickAction, ...] = (
    QuickAction("time", "What time is it?", "system.current_datetime", "clock"),
    QuickAction("status", "System status", "system.status", "gauge"),
    QuickAction("recording_check", "Check latest recording", "recordings.check", "pulse"),
    QuickAction("recording_open", "Check & open latest recording", "recordings.check", "screen",
                _args(open_in_player=True)),
    QuickAction("vol_up", "Volume up", "system.volume", "volume-up", _args(action="up")),
    QuickAction("vol_down", "Volume down", "system.volume", "volume-down", _args(action="down")),
    QuickAction("mute", "Mute", "system.volume", "mute", _args(action="mute")),
    QuickAction("unmute", "Unmute", "system.volume", "volume", _args(action="unmute")),
    QuickAction("clip_translate", "Copied text: translate", "", "translate", prompt=(
        "Translate the text I copied (clipboard_read): into English, or into Hindi if it's "
        "already English. Show it, then ask if I want it copied.")),
    QuickAction("clip_summary", "Copied text: summarise", "", "summary", prompt=(
        "Summarise the text I copied (clipboard_read) in a few short points.")),
    QuickAction("clip_explain", "Copied text: explain", "", "explain", prompt=(
        "Explain the text I copied (clipboard_read) in simple words.")),
    QuickAction("clip_fix", "Copied text: fix grammar", "", "fix", prompt=(
        "Fix the grammar and spelling of the text I copied (clipboard_read), keeping my "
        "meaning, tone and language. Copy the corrected text with clipboard_copy and say so.")),
)  # fmt: skip
