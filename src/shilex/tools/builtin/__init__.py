"""Built-in tools shipped with the core."""

from __future__ import annotations

from shilex.tools.builtin.apps import app_tools
from shilex.tools.builtin.clipboard import clipboard_tools
from shilex.tools.builtin.clock import datetime_tool
from shilex.tools.builtin.media import media_tools
from shilex.tools.builtin.system_control import system_tools
from shilex.tools.spec import ToolSpec


def builtin_tools() -> list[ToolSpec]:
    return [datetime_tool(), *app_tools(), *system_tools(), *media_tools(), *clipboard_tools()]


__all__ = ["builtin_tools"]
