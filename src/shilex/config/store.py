"""Load, migrate and atomically persist AppSettings."""

from __future__ import annotations

import json
import logging
import os
import tempfile
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any, ClassVar

from pydantic import ValidationError

from shilex.config.schema import AppSettings
from shilex.core.events import EventBus, EventPayload
from shilex.version import SETTINGS_SCHEMA_VERSION

log = logging.getLogger(__name__)

# version -> function upgrading a raw dict from that version to version+1
Migrator = Callable[[dict[str, Any]], dict[str, Any]]


def _v1_to_v2(raw: dict[str, Any]) -> dict[str, Any]:
    # Web search was on by default in v1 but fails on unbilled Gemini keys.
    ai = raw.setdefault("ai", {})
    if isinstance(ai, dict):
        ai["web_search"] = False
    return raw


def _v2_to_v3(raw: dict[str, Any]) -> dict[str, Any]:
    # The web-search switch became a choice of provider.
    ai = raw.setdefault("ai", {})
    if isinstance(ai, dict):
        ai["search"] = "google" if ai.pop("web_search", False) else "off"
    return raw


def _v3_to_v4(raw: dict[str, Any]) -> dict[str, Any]:
    # Closing the window now quits by default (staying in the menu bar confused users).
    general = raw.setdefault("general", {})
    if isinstance(general, dict):
        general["keep_in_menu_bar"] = False
    return raw


MIGRATIONS: dict[int, Migrator] = {1: _v1_to_v2, 2: _v2_to_v3, 3: _v3_to_v4}


class SettingsChanged(EventPayload):
    event_type: ClassVar[str] = "settings.changed"
    sections: tuple[str, ...]


class SettingsStore:
    def __init__(self, path: Path, bus: EventBus | None = None) -> None:
        self._path = path
        self._bus = bus
        self._lock = threading.Lock()
        self._settings = self._load()

    @property
    def current(self) -> AppSettings:
        return self._settings.model_copy(deep=True)

    def update(self, mutate: Callable[[AppSettings], None]) -> AppSettings:
        """Apply ``mutate`` to a copy, validate, persist, then publish the diff."""
        with self._lock:
            draft = self._settings.model_copy(deep=True)
            mutate(draft)
            validated = AppSettings.model_validate(draft.model_dump())
            changed = tuple(
                name
                for name in AppSettings.model_fields
                if getattr(validated, name) != getattr(self._settings, name)
            )
            self._write(validated)
            self._settings = validated
        if changed and self._bus is not None:
            self._bus.publish(SettingsChanged(sections=changed))
        return validated.model_copy(deep=True)

    def _load(self) -> AppSettings:
        if not self._path.exists():
            settings = AppSettings()
            self._write(settings)
            return settings
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
            raw = _migrate(raw)
            return AppSettings.model_validate(raw)
        except (OSError, ValueError, ValidationError) as exc:
            backup = self._path.with_suffix(".corrupt.json")
            log.error("settings unreadable (%s); backing up to %s", type(exc).__name__, backup)
            try:
                self._path.replace(backup)
            except OSError:
                pass
            settings = AppSettings()
            self._write(settings)
            return settings

    def _write(self, settings: AppSettings) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        data = json.dumps(settings.model_dump(mode="json"), indent=2, ensure_ascii=False)
        fd, tmp = tempfile.mkstemp(dir=self._path.parent, prefix=".settings-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(data)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, self._path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise


def _migrate(raw: dict[str, Any]) -> dict[str, Any]:
    version = int(raw.get("schema_version", 1))
    if version > SETTINGS_SCHEMA_VERSION:
        raise ValueError(f"settings from a newer app version ({version})")
    while version < SETTINGS_SCHEMA_VERSION:
        raw = MIGRATIONS[version](raw)
        version += 1
        raw["schema_version"] = version
    return raw
