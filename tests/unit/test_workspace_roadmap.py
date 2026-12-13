"""Regression coverage for reviewed workspace changes and local tracking."""

from __future__ import annotations

import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from shilex.core.clock import FakeClock
from shilex.core.events import EventBus
from shilex.integrations.google.auth import built_in_client
from shilex.personal.app_limits import AppLimits
from shilex.personal.files import FileProblem
from shilex.personal.workspace_actions import SaveArgs, _load, _save, _transcript, takeaways
from shilex.personal.workspace_files import MoveArgs, _move, _prepare
from shilex.platform.macos import selection
from shilex.storage.database import Database
from shilex.storage.repositories import MetaStore


def test_move_checks_source_and_never_overwrites(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    downloads, destination = tmp_path / "Downloads", tmp_path / "Screenshots"
    downloads.mkdir()
    destination.mkdir()
    source = downloads / "Screen.png"
    source.write_bytes(b"sample")
    args = MoveArgs(path=str(source), folder=str(destination), name="Meeting.png")
    plan = _prepare(args)
    source.write_bytes(b"edited screenshot")
    with pytest.raises(FileProblem, match="changed"):
        _move(plan)
    plan = _prepare(args)
    target = destination / args.name
    target.write_bytes(b"existing")
    with pytest.raises(FileProblem, match="already exists"):
        _move(plan)
    assert target.read_bytes() == b"existing"
    assert source.read_bytes() == b"edited screenshot"
    target.unlink()
    _move(plan)
    assert not source.exists()
    assert target.read_bytes() == b"edited screenshot"


def test_tab_sessions_reopen_only_valid_distinct_links(tmp_path):
    args = SaveArgs(name="Reading list", urls=["https://example.com/a", "https://example.com/a"])
    path = _save(tmp_path, args)
    assert path.read_text().startswith("# Reading list\n")
    assert _load(tmp_path, args) == ["https://example.com/a"]
    with pytest.raises(FileExistsError):
        _save(tmp_path, args)
    for url in (
        "file:///tmp/archive",
        "https://example.com/?token=abc",
        "https://user:x@example.com",
    ):
        with pytest.raises(ValueError):
            _save(tmp_path, SaveArgs(name="Unsafe", urls=[url]))


def test_takeaways_are_bounded_and_deduplicated():
    sentence = "This is a detailed example from the article about local accessibility support."
    assert takeaways(f"{sentence}\n{sentence}\nSkip\n4:23") == [sentence]


def test_video_transcript_does_not_infer_transcript_from_video_durations():
    assert _transcript("Related videos\n1:20\nAnother video\n5:24\nThird video") == ""
    assert _transcript("Transcript\n0:05 First example.\n0:10 Second example.") == (
        "First example.\n Second example."
    )


def test_app_limit_warns_once_and_resets_at_midnight(tmp_path):
    clock = FakeClock(datetime(2026, 12, 13, 23, 55, tzinfo=UTC))
    bus = EventBus()
    events = []
    bus.subscribe(lambda event: events.append(event.payload))
    db = Database(tmp_path / "usage.db")
    db.open()
    try:
        limits = AppLimits(clock, bus, MetaStore(db), foreground=None)
        limits.set("Editor.exe", 1)
        limits._sample("editor.exe")
        for _ in range(15):
            clock.advance(5)
            limits._sample("editor.exe")
        assert limits.list()["editor.exe"].seconds == 75
        assert len(events) == 1
        clock.advance(300)
        limits._sample("editor.exe")
        assert limits.list()["editor.exe"].seconds == 0
        assert not limits.list()["editor.exe"].notified
    finally:
        db.close()


def test_mac_selection_checks_focus_and_password_fields(monkeypatch):
    app = SimpleNamespace(processIdentifier=lambda: 999, localizedName=lambda: "Editor",
                          bundleIdentifier=lambda: "com.example.editor")  # fmt: skip
    focused = SimpleNamespace(AXSelectedText="The selected text", AXSubrole="AXStandardTextField")
    frontmost = [app]
    toolkit = SimpleNamespace(NSWorkspace=SimpleNamespace(
        sharedWorkspace=lambda: SimpleNamespace(frontmostApplication=lambda: frontmost[0])
    ))  # fmt: skip
    monkeypatch.setitem(sys.modules, "AppKit", toolkit)
    monkeypatch.setattr(selection.ax, "is_trusted", lambda: True)
    monkeypatch.setattr(
        selection.ax, "app_element", lambda _: SimpleNamespace(AXFocusedUIElement=focused)
    )
    monkeypatch.setattr(selection.ax, "attr", lambda obj, name: getattr(obj, name, None))
    assert selection.read_selection([]) == "The selected text"
    assert selection.read_selection(["com.example.editor"]) == ""
    focused.AXSubrole = "AXSecureTextField"
    assert selection.read_selection([]) == ""
    frontmost[0] = None
    assert selection.read_selection([]) == ""


def test_bundled_google_client_uses_desktop_resource(tmp_path, monkeypatch):
    resource = tmp_path / "google_client.json"
    monkeypatch.setattr("shilex.integrations.google.auth.BUILT_IN_CLIENT_FILE", resource)
    try:
        built_in_client.cache_clear()
        assert built_in_client() is None
        built_in_client.cache_clear()
        resource.write_text(json.dumps({"installed": {
            "client_id": "test.apps.googleusercontent.com", "client_secret": "placeholder",
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": ["http://localhost"],
        }}))  # fmt: skip
        client = built_in_client()
        assert client is not None and client.client_id == "test.apps.googleusercontent.com"
    finally:
        built_in_client.cache_clear()
