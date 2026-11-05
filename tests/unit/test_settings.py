import json

import pytest
from pydantic import ValidationError

from shilex.config.store import SettingsStore
from shilex.core.events import EventBus


def test_creates_defaults(tmp_path):
    path = tmp_path / "settings.json"
    store = SettingsStore(path)
    assert path.exists()
    assert store.current.voice.voice_confirmation is True
    assert "api_key" not in path.read_text()


def test_update_persists_and_publishes(tmp_path):
    bus = EventBus()
    seen = []
    bus.subscribe(lambda e: seen.append(e.payload.sections), types={"settings.changed"})
    path = tmp_path / "settings.json"
    store = SettingsStore(path, bus)

    def change(s):
        s.appearance.reduce_motion = True

    store.update(change)
    assert seen == [("appearance",)]
    assert SettingsStore(path).current.appearance.reduce_motion is True


def test_invalid_update_rejected_and_not_persisted(tmp_path):
    store = SettingsStore(tmp_path / "s.json")
    with pytest.raises(ValidationError):
        store.update(lambda s: setattr(s.ai, "idle_disconnect_minutes", 0))
    assert store.current.ai.idle_disconnect_minutes == 10


def test_corrupt_file_backed_up(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("{not json")
    store = SettingsStore(path)
    assert store.current.schema_version == 4
    assert (tmp_path / "settings.corrupt.json").exists()


def test_unknown_keys_ignored(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(
        json.dumps({"schema_version": 1, "bogus": 1, "voice": {"listen_timeout_s": 90, "old": 1}})
    )
    assert SettingsStore(path).current.voice.listen_timeout_s == 90


def test_current_is_a_copy(tmp_path):
    store = SettingsStore(tmp_path / "s.json")
    store.current.appearance.reduce_motion = True
    assert store.current.appearance.reduce_motion is False


def test_v1_settings_migrate_web_search_off(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"schema_version": 1, "ai": {"web_search": True, "model": "m"}}))
    current = SettingsStore(path).current
    assert current.schema_version == 4
    assert current.ai.search == "off" and current.ai.model == "m"


def test_v2_web_search_switch_becomes_google_provider(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"schema_version": 2, "ai": {"web_search": True}}))
    assert SettingsStore(path).current.ai.search == "google"
    path.write_text(json.dumps({"schema_version": 2, "ai": {"web_search": False}}))
    assert SettingsStore(path).current.ai.search == "off"


def test_v3_close_button_now_quits(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"schema_version": 3, "general": {"keep_in_menu_bar": True}}))
    assert SettingsStore(path).current.general.keep_in_menu_bar is False
