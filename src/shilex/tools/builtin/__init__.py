"""Built-in tools shipped with the core."""

from __future__ import annotations

from collections.abc import Callable

from shilex.tools.builtin.apps import app_tools
from shilex.tools.builtin.clipboard import clipboard_tools
from shilex.tools.builtin.clock import datetime_tool
from shilex.tools.builtin.media import media_tools
from shilex.tools.builtin.recordings import recording_tool
from shilex.tools.builtin.system_control import system_tools
from shilex.tools.spec import ToolSpec


def builtin_tools(recordings_folder: Callable[[], str] | None = None) -> list[ToolSpec]:
    tools = [datetime_tool(), *app_tools(), *system_tools(), *media_tools(), *clipboard_tools()]
    if recordings_folder is not None:
        tools.append(recording_tool(recordings_folder))
    return tools


__all__ = ["builtin_tools"]
