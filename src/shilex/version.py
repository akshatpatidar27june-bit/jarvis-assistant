"""Single source of truth for the application version.

Nothing else in the codebase may contain a version string. Packaging reads
APP_VERSION from this file (see ``[tool.hatch.version]`` in pyproject.toml).
"""

from __future__ import annotations

from typing import Final, Literal

APP_VERSION: Final = "0.1.0"

# Release channel this build was produced for. Users may opt into another
# channel in settings once an updater exists.
BUILD_CHANNEL: Final[Literal["dev", "beta", "stable"]] = "beta"

# Bumped whenever the persisted settings document changes shape.
SETTINGS_SCHEMA_VERSION: Final = 4

# Bumped whenever the event envelope or a published payload changes shape.
EVENT_SCHEMA_VERSION: Final = 1
