from __future__ import annotations

import sys
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QMimeData

from shilex.core.clock import FakeClock
from shilex.core.events import EventBus
from shilex.personal.desktop_utilities import DesktopUtilities, parse_reminder
from shilex.storage.database import Database
from shilex.storage.repositories import MetaStore
from shilex.ui.bridge.desktop_utilities import clipboard_text


@pytest.fixture
def services(tmp_path):
    db = Database(tmp_path / "utilities.db")
    db.open()
    clock = FakeClock(datetime(2026, 12, 13, tzinfo=UTC))
    flag = SimpleNamespace(enabled=False)
    bus = EventBus()
    meta = MetaStore(db)
    yield DesktopUtilities(clock, bus, meta, lambda: flag.enabled), clock, flag, bus, meta
    db.close()


def test_history_limits_filters_and_pauses(services):
    history, clock, flag, _, _ = services
    history.record("Skipped while disabled")
    assert not history.history()
    flag.enabled = True
    for i in range(21):
        history.record(f"Sample note {i}")
    history.record("https://example.org/guide")
    clock.advance(600)
    history.record("https://example.org/later")
    history.record("https://example.org/?access_token=hidden")
    history.record("543210")
    assert len(history.history()) == 20
    assert history.history(kind="link", minutes_ago=10)[0].text.endswith("/guide")
    assert len(history.history(kind="link")) == 2
    flag.enabled = False
    history.record("Paused")
    assert not history.history("Paused")
    history.clear_history()
    assert not history.history()


def test_private_mime_never_exposes_text():
    mime = QMimeData()
    mime.setText("Sample value")
    assert clipboard_text(mime) == "Sample value"
    mime.setData('application/x-qt-windows-mime;value="CanIncludeInClipboardHistory"', b"\x00" * 4)
    assert clipboard_text(mime) == ""


async def test_pending_reminders_survive_restart_and_cancel(services):
    utilities, clock, flag, bus, meta = services
    observed = []
    bus.subscribe(lambda event: observed.append(event.to_json_dict()))
    utilities.start()
    keep = utilities.add_reminder(60, "Check the export")
    canceled = utilities.add_reminder(30, "Cancel this")
    assert utilities.cancel_reminder(canceled.id)
    utilities.stop()

    restarted = DesktopUtilities(clock, bus, meta, lambda: flag.enabled)
    restarted.start()
    try:
        assert restarted.reminders() == [keep]
        clock.advance(60)
        restarted._deliver()
        restarted._deliver()
        due = [item for item in observed if item["type"] == "desktop_utilities.reminder_due"]
        assert [item["payload"]["label"] for item in due] == ["Check the export"]
        assert not restarted.reminders()
    finally:
        restarted.stop()


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Remind me in 25 minutes to check the oven", (1500, "check the oven")),
        ("set a timer for 5 seconds", (5, "Timer finished")),
        ("5 minute baad paani peena yaad dilana", (300, "paani peena yaad dilana")),
        ("show timers", None),
    ],
)
def test_typed_reminder_parser(text, expected):
    assert parse_reminder(text) == expected


@pytest.mark.skipif(sys.platform != "win32", reason="Windows UI Automation")
def test_capture_reads_selected_range_and_protects_password_controls(monkeypatch):
    from shilex.platform.windows import selection

    pattern = SimpleNamespace(GetSelection=lambda: ranges, QueryInterface=lambda _: pattern)
    ranges = SimpleNamespace(
        Length=1, GetElement=lambda _: SimpleNamespace(GetText=lambda limit: "Selected words")
    )
    element = SimpleNamespace(
        CurrentProcessId=111, CurrentIsPassword=False, GetCurrentPattern=lambda _: pattern
    )
    app = SimpleNamespace(pid=111, bundle_id="sample.exe", name="sample")
    monkeypatch.setattr(selection.win_input, "foreground_window", lambda: 1)
    monkeypatch.setattr(selection.win_input, "window_pid", lambda hwnd: 111)
    monkeypatch.setattr(selection, "_app_for", lambda pid: app)
    monkeypatch.setattr(
        selection,
        "uia_for_thread",
        lambda: (
            SimpleNamespace(IUIAutomationTextPattern=object()),
            SimpleNamespace(GetFocusedElement=lambda: element),
        ),
    )
    assert selection.read_selection([]) == "Selected words"
    assert selection.read_selection(["sample.exe"]) == ""
    element.CurrentIsPassword = True
    assert selection.read_selection([]) == ""
