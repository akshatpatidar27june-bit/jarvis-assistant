"""Filesystem locations for user data. No other module builds paths by hand."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from platformdirs import PlatformDirs

from shilex.branding import APP_AUTHOR, APP_ID


@dataclass(frozen=True)
class AppPaths:
    config_dir: Path
    data_dir: Path
    log_dir: Path
    cache_dir: Path

    @property
    def settings_file(self) -> Path:
        return self.config_dir / "settings.json"

    @property
    def database_file(self) -> Path:
        return self.data_dir / "shilex.db"

    @classmethod
    def default(cls) -> AppPaths:
        """Platform locations, overridable via SHILEX_HOME for dev/testing."""
        override = os.environ.get("SHILEX_HOME")
        if override:
            return cls.under(Path(override))
        dirs = PlatformDirs(appname=APP_ID, appauthor=APP_AUTHOR)
        return cls(
            config_dir=Path(dirs.user_config_dir),
            data_dir=Path(dirs.user_data_dir),
            log_dir=Path(dirs.user_log_dir),
            cache_dir=Path(dirs.user_cache_dir),
        )

    @classmethod
    def under(cls, root: Path) -> AppPaths:
        return cls(
            config_dir=root / "config",
            data_dir=root / "data",
            log_dir=root / "logs",
            cache_dir=root / "cache",
        )

    def ensure(self) -> None:
        for d in (self.config_dir, self.data_dir, self.log_dir, self.cache_dir):
            d.mkdir(parents=True, exist_ok=True)
            try:
                d.chmod(0o700)
            except OSError:  # pragma: no cover - e.g. Windows ACLs
                pass
