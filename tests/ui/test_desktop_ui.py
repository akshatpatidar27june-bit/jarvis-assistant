"""UI tests: view models, QML loading, and the confirmation round trip."""

import time

import pytest

pytest.importorskip("PySide6.QtQuick")

from shilex.app.core import CoreOptions
from shilex.app.paths import AppPaths
from shilex.app.runtime import CoreRuntime
from shilex.ui.viewmodels.conversation import TranscriptModel
from shilex.ui.viewmodels.status import StatusViewModel
from shilex.ui.viewmodels.tasks import ConfirmationsViewModel, TasksViewModel


def test_status_view_model():
    vm = StatusViewModel()
    vm.handle("assistant.state_changed", {"state": "listening", "previous": "idle", "detail": ""})
    vm.handle(
        "connection.state_changed",
        {"service": "ai", "state": "backoff", "detail": "x", "retry_in_s": 4.0},
    )
    vm.handle(
        "connection.state_changed",
        {"service": "gmail", "state": "offline", "detail": "", "retry_in_s": None},
    )
    vm.handle("audio.level", {"source": "mic", "level": 0.5})
    assert vm.property("assistantState") == "listening"
    assert vm.property("connectionState") == "backoff"
    assert vm.property("retryIn") == 4.0
    assert vm.property("micLevel") == 0.5


def test_status_view_model_volume_indicator():
    vm = StatusViewModel()
    vm.handle("volume.changed", {"level": 30, "muted": False})
    vm.handle("volume.changed", {"level": 30, "muted": True})
    assert (vm.volumeLevel, vm.volumeMuted, vm.volumeSerial) == (30, True, 2)


def test_transcript_updates_in_place():
    model = TranscriptModel()
    model.handle(
        "transcript.updated", {"role": "user", "turn_id": "t1", "text": "Chrome", "final": False}
    )
    model.handle(
        "transcript.updated",
        {"role": "user", "turn_id": "t1", "text": "Chrome kholo", "final": True},
    )
    model.handle(
        "transcript.updated",
        {"role": "assistant", "turn_id": "t2", "text": "Opening", "final": True},
    )
    assert model.rowCount() == 2
    assert model._rows[0]["text"] == "Chrome kholo" and model._rows[0]["final"]


def test_tasks_and_confirmations_view_models():
    tasks, cfms = TasksViewModel(), ConfirmationsViewModel()
    task = {"id": "a", "title": "Open Chrome", "state": "running", "steps": []}
    tasks.handle("task.updated", {"change": "created", "task": task})
    assert tasks.property("activeCount") == 1 and tasks.property("hasCurrent")
    tasks.handle("task.updated", {"change": "state", "task": {**task, "state": "completed"}})
    assert tasks.property("activeCount") == 0
    assert tasks.property("recent")[0]["state"] == "completed"
    req = {"id": "c1", "preview": {"title": "Send"}, "allowed_origins": ["desktop"]}
    cfms.handle("confirmation.requested", {"request": req})
    assert cfms.property("count") == 1 and cfms.property("first")["id"] == "c1"
    cfms.handle("confirmation.resolved", {"request": req})
    assert cfms.property("count") == 0


@pytest.fixture
def runtime(tmp_path):
    rt = CoreRuntime(
        CoreOptions(
            paths=AppPaths.under(tmp_path), provider="scripted", memory_vault=True, audio=False
        )
    )
    rt.start()
    yield rt
    rt.stop()


def test_qml_loads_without_warnings_and_confirm_button_path(qtbot, runtime):
    from shilex.platform.base import RunningApp
    from shilex.ui.app_window import build_engine
    from shilex.ui.bridge.core_bridge import CoreBridge

    bridge = CoreBridge(runtime)
    warnings = []
    engine = build_engine(bridge)
    engine.warnings.connect(lambda ws: warnings.extend(w.toString() for w in ws))
    assert engine.rootObjects(), "Main.qml failed to load"

    async def running():
        return [RunningApp("Safari", "com.apple.Safari", 7)]

    core = runtime.core
    core.platform.app_control.running = running
    future = runtime.submit(
        lambda g: g.connector_connect("gemini", "AIza-ui-test-key-0123456789abcdef")
    )
    assert future.result(5).ok
    qtbot.waitUntil(lambda: core.session.connected, timeout=3000)

    from shilex.ai.provider import ToolCallRequested

    runtime._loop.call_soon_threadsafe(
        core.provider.push, ToolCallRequested("c1", "quit_application", {"name": "safari"})
    )
    qtbot.waitUntil(lambda: bridge.confirmations.property("count") == 1, timeout=3000)
    request_id = bridge.confirmations.property("first")["id"]
    bridge.resolveConfirmation(request_id, False)  # what the Cancel button calls
    qtbot.waitUntil(lambda: bridge.confirmations.property("count") == 0, timeout=3000)
    qtbot.wait(200)
    assert [w for w in warnings if "TypeError" in w or "ReferenceError" in w] == []
    del engine
    time.sleep(0.05)


def test_google_client_file_validation(qtbot, runtime, tmp_path):
    from shilex.ui.bridge.core_bridge import CoreBridge

    bridge = CoreBridge(runtime)
    bad = tmp_path / "bad.json"
    bad.write_text('{"hello": 1}')
    bridge.connectGoogleFromFile(bad.as_uri())
    result = bridge.connections.property("lastResult")
    assert result["id"] == "google" and not result["ok"]


def test_floating_approval_popup_shows_when_minimized(qtbot, runtime):
    from shilex.ai.provider import ToolCallRequested
    from shilex.ui.app_window import build_engine
    from shilex.ui.bridge.core_bridge import CoreBridge

    bridge = CoreBridge(runtime)
    engine = build_engine(bridge)
    main = engine.rootObjects()[0]
    core = runtime.core
    # This checks the popup, so resolve the sample number without querying the OS address book.
    runtime.submit(
        lambda _g: core.contacts.save("Sample contact", phones=["+919876543210"])
    ).result(5)
    assert (
        runtime.submit(lambda g: g.connector_connect("gemini", "AIza-ui-test-key-0123456789abcdef"))
        .result(5)
        .ok
    )
    qtbot.waitUntil(lambda: core.session.connected, timeout=3000)
    runtime._loop.call_soon_threadsafe(
        core.provider.push,
        ToolCallRequested("c1", "whatsapp_send", {"to": "+919876543210", "message": "hi"}),
    )
    qtbot.waitUntil(lambda: bridge.confirmations.property("count") == 1, timeout=3000)

    def popup():
        from PySide6.QtGui import QGuiApplication

        return next(w for w in QGuiApplication.topLevelWindows() if "approval" in w.title())

    main.showMinimized()
    qtbot.waitUntil(lambda: popup().isVisible(), timeout=2000)
    bridge.resolveConfirmation(bridge.confirmations.property("first")["id"], False)
    qtbot.waitUntil(lambda: not popup().isVisible(), timeout=2000)
    del engine


def test_conversation_panel_shows_saved_history_once():
    from shilex.ui.viewmodels.conversation import TranscriptModel

    model = TranscriptModel()
    turns = [
        {"role": "user", "text": "757 wala number", "at": "2026-10-12T16:15:50+05:30"},
        {"role": "assistant", "text": "Didi", "at": "2026-10-12T16:16:50+05:30"},
    ]
    model.load_history(turns)
    assert model.rowCount() == 2
    assert model._rows[0]["time"] == "12 Oct, 4:15 PM"
    model.load_history(turns)  # a later snapshot refresh doesn't duplicate
    assert model.rowCount() == 2
    model.clear()
    assert model.rowCount() == 0


def test_window_fits_a_small_screen_with_the_command_bar_visible(qtbot, runtime):
    """Windows laptops at 125-150% scaling have little height; the mic bar must stay on screen."""
    from PySide6.QtCore import QPointF
    from PySide6.QtQuick import QQuickItem

    from shilex.ui.app_window import build_engine
    from shilex.ui.bridge.core_bridge import CoreBridge

    engine = build_engine(CoreBridge(runtime))
    main = engine.rootObjects()[0]
    room = main.screen().availableGeometry()  # 800x600 on the offscreen test screen
    qtbot.waitUntil(lambda: main.height() > 0, timeout=2000)
    qtbot.wait(100)
    assert main.width() <= room.width() and main.height() <= room.height()
    bar = main.findChild(QQuickItem, "commandBar")
    assert bar is not None and bar.isVisible()
    bottom = bar.mapToScene(QPointF(0, bar.height())).y()
    assert bar.height() > 0 and bottom <= main.height() + 0.5
    del engine
