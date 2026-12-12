"""Interaction regressions for the redesigned desktop presentation layer.

The real bridge and scripted core provide view models. Only action slots are
recorded, so exercising a button cannot access the microphone or other apps.
"""

from __future__ import annotations

import json

import pytest
from PySide6.QtCore import QEvent, QMetaObject, QObject, QPointF, QSize, Qt, QUrl, Slot
from PySide6.QtGui import QWindow
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest

from shilex.app.core import CoreOptions
from shilex.app.paths import AppPaths
from shilex.app.runtime import CoreRuntime
from shilex.branding import LICENSE_VERSION
from shilex.ui.app_window import build_engine
from shilex.ui.bridge.core_bridge import CoreBridge


class RecordingBridge(CoreBridge):
    """Keep production view models while recording user-initiated UI actions."""

    def __init__(self, runtime):
        self.actions = []
        super().__init__(runtime)

    @Slot(str)
    def sendText(self, text):
        self.actions.append(("send", text))

    @Slot(str, "QVariantList")
    def runRehearsal(self, routine_id, steps):
        self.actions.append(("rehearse", routine_id, steps))

    @Slot()
    def toggleListening(self):
        self.actions.append(("listen",))

    @Slot()
    def toggleLiveScreen(self):
        self.actions.append(("screen",))

    @Slot()
    def toggleGestures(self):
        self.actions.append(("gestures",))

    @Slot()
    def interrupt(self):
        self.actions.append(("interrupt",))

    @Slot(str, bool)
    def resolveConfirmation(self, request_id, approve):
        self.actions.append(("confirm", request_id, approve))


@pytest.fixture
def desktop(qtbot, qapp, tmp_path):
    config = tmp_path / "config"
    config.mkdir()
    (config / "settings.json").write_text(
        json.dumps(
            {
                "general": {"license_accepted": LICENSE_VERSION, "setup_done": True},
                "ai": {"connect_on_startup": False},
                "updates": {"check_automatically": False},
            }
        ),
        encoding="utf-8",
    )
    runtime = CoreRuntime(
        CoreOptions(
            paths=AppPaths.under(tmp_path),
            provider="scripted",
            memory_vault=True,
            audio=False,
        )
    )
    runtime.start()
    bridge = RecordingBridge(runtime)
    qtbot.wait(150)
    # Avoid live connectivity probes when the diagnostics page is instantiated.
    bridge.diagnostics.set_report(
        [
            {
                "id": "ui-test",
                "label": "UI test",
                "status": "skipped",
                "detail": "Scripted test",
                "fix": "",
                "duration_ms": 0,
            },
        ],
        "Scripted UI test",
        "skipped",
        "test",
    )
    engine = build_engine(bridge)
    assert engine.rootObjects(), "The desktop QML shell must load"
    window = engine.rootObjects()[0]
    window.setMinimumSize(QSize(1, 1))
    window.requestActivate()
    qtbot.wait(150)
    yield window, bridge
    window.close()
    engine.deleteLater()
    qapp.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    runtime.stop()


def _item(window, name):
    item = window.findChild(QQuickItem, name)
    assert item is not None, f"Missing UI control: {name}"
    return item


def _visual_item(parent, name):
    items = [parent]
    while items:
        item = items.pop()
        if item.objectName() == name:
            return item
        items.extend(item.childItems())
    pytest.fail(f"Missing visual control: {name}")


def _click(item):
    assert item.isVisible() and item.property("enabled")
    assert QMetaObject.invokeMethod(item, "clicked", Qt.ConnectionType.DirectConnection)


def _qml_messages(qtlog):
    return [
        r.message
        for r in qtlog.records
        if ".qml" in r.message
        or "QQml" in r.message
        or "QML" in r.message
        or (r.context is not None and ".qml" in (r.context.file or ""))
    ]


def test_rehearsal_submits_only_reviewed_steps_and_keeps_saved_routine(desktop, qtbot, qtlog):
    window, bridge = desktop
    window.resize(760, 540)
    _click(_item(window, "rehearsalButton"))
    picker = _item(window, "rehearsalRoutinePicker")
    qtbot.waitUntil(lambda: picker.property("currentText") == "End of day")
    popup = window.findChild(QObject, "rehearsalDialog")
    content = popup.property("contentItem")
    original = bridge.routines.items[0]
    assert original["name"] == "End of day"
    assert bridge.actions == []

    qtbot.waitUntil(lambda: popup.property("opened"))
    _click(_visual_item(content, "rehearsalUp1"))
    checkbox = _visual_item(content, "rehearsalInclude1")
    checkbox.forceActiveFocus()
    QTest.keyClick(window, Qt.Key.Key_Space)
    assert checkbox.property("checked") is False
    field = _visual_item(content, "rehearsalStep0")
    field.forceActiveFocus()
    QTest.keyClick(window, Qt.Key.Key_A, Qt.KeyboardModifier.ControlModifier)
    QTest.keyClick(window, Qt.Key.Key_X)
    assert bridge.actions == []
    _click(_item(window, "rehearsalRun"))
    assert bridge.actions == [("rehearse", original["id"], ["x", *original["steps"][2:]])]
    assert not _item(window, "rehearsalRun").property("enabled")
    bridge.rehearsalFinished.emit("Connect Gemini to run this plan.")
    assert popup.property("opened")
    assert popup.property("message") == "Connect Gemini to run this plan."
    _click(_item(window, "rehearsalRun"))
    bridge.rehearsalFinished.emit("")
    qtbot.waitUntil(lambda: not popup.property("opened"))

    _click(_item(window, "rehearsalButton"))
    qtbot.waitUntil(lambda: popup.property("opened"))
    assert _visual_item(content, "rehearsalStep0").property("text") == original["steps"][0]
    assert _visual_item(content, "rehearsalInclude1").property("checked") is True
    assert _qml_messages(qtlog) == []


def test_companion_stays_visible_when_dashboard_is_minimized(desktop, qtbot, qtlog, tmp_path):
    window, bridge = desktop
    companion = window.findChild(QWindow, "desktopCompanion")
    assert companion is not None and not companion.isVisible()
    _click(_item(window, "desktopCompanionToggle"))
    qtbot.waitUntil(companion.isVisible)
    window.showMinimized()
    qtbot.waitUntil(lambda: window.visibility() == QWindow.Visibility.Minimized)
    assert companion.isVisible()

    _click(_item(companion, "companionTalk"))
    _click(_item(companion, "companionStop"))
    assert bridge.actions[-2:] == [("listen",), ("interrupt",)]
    _click(_item(companion, "companionTasks"))
    check = _item(companion, "companionCheck")
    assert not check.property("enabled")
    bridge.setRecordingsFolder(QUrl.fromLocalFile(str(tmp_path)))
    qtbot.waitUntil(lambda: check.property("enabled"))
    _click(check)
    qtbot.waitUntil(lambda: "No supported videos" in bridge.notices.message)
    _click(_item(companion, "companionHide"))
    qtbot.waitUntil(lambda: not companion.isVisible())
    assert _qml_messages(qtlog) == []


def test_all_pages_and_settings_keep_command_bar_reachable(desktop, qtbot, qtlog):
    window, bridge = desktop
    for width, height in ((760, 540), (1280, 720), (1460, 900)):
        window.resize(width, height)
        for index in range(6):
            bridge.navigate.emit(index, "")
            qtbot.wait(50)
            assert window.property("currentPage") == index
            bar = _item(window, "commandBar")
            assert bar.isVisible() and bar.height() > 0
            top = bar.mapToScene(QPointF(0, 0))
            bottom = bar.mapToScene(QPointF(bar.width(), bar.height()))
            assert top.x() >= -0.5 and top.y() >= -0.5
            assert bottom.x() <= window.width() + 0.5
            assert bottom.y() <= window.height() + 0.5
    window.resize(760, 540)
    settings = next(i for i in window.findChildren(QQuickItem) if i.property("sections"))
    for index, section in enumerate(settings.property("sections").toVariant()):
        bridge.navigate.emit(5, section)
        qtbot.wait(40)
        assert settings.property("current") == index
    assert _qml_messages(qtlog) == []


def test_keyboard_navigation_and_command_controls_keep_existing_actions(desktop, qtbot, qtlog):
    window, bridge = desktop
    for key, index in (
        (Qt.Key.Key_1, 0),
        (Qt.Key.Key_2, 1),
        (Qt.Key.Key_3, 2),
        (Qt.Key.Key_4, 3),
        (Qt.Key.Key_5, 4),
        (Qt.Key.Key_Comma, 5),
    ):
        QTest.keyClick(window, key, Qt.KeyboardModifier.ControlModifier)
        qtbot.wait(40)
        assert window.property("currentPage") == index
    QTest.keyClick(window, Qt.Key.Key_K, Qt.KeyboardModifier.ControlModifier)
    qtbot.wait(30)
    assert window.property("currentPage") == 0
    field = _item(window, "commandInput")
    assert field.hasActiveFocus()
    field.setProperty("text", "Show the calendar")
    QTest.keyClick(window, Qt.Key.Key_Return)
    assert bridge.actions[-1] == ("send", "Show the calendar")
    assert field.property("text") == ""
    field.setProperty("text", "Remember my preference")
    _click(_item(window, "sendButton"))
    assert bridge.actions[-1] == ("send", "Remember my preference")
    assert field.property("text") == ""
    for name, action in (
        ("listenButton", "listen"),
        ("screenButton", "screen"),
        ("gesturesButton", "gestures"),
    ):
        _click(_item(window, name))
        assert bridge.actions[-1] == (action,)
    bridge.status.handle("assistant.state_changed", {"state": "speaking"})
    qtbot.wait(20)
    _click(_item(window, "stopButton"))
    assert bridge.actions[-1] == ("interrupt",)
    QTest.keyClick(window, Qt.Key.Key_Escape)
    assert bridge.actions[-1] == ("interrupt",)
    assert _qml_messages(qtlog) == []


def test_avatar_uses_real_state_levels_and_reduced_motion(desktop, qtbot, qtlog):
    window, bridge = desktop
    avatar = _item(window, "assistantAvatar")
    for state in (
        "idle",
        "listening",
        "thinking",
        "speaking",
        "executing",
        "awaiting_confirmation",
        "success",
        "error",
        "offline",
    ):
        bridge.status.handle("assistant.state_changed", {"state": state})
        bridge.status.handle("audio.level", {"source": "mic", "level": 0.4})
        bridge.status.handle("audio.level", {"source": "speaker", "level": 0.7})
        qtbot.wait(45)
        assert avatar.property("mode") == state
        assert avatar.property("micLevel") == pytest.approx(0.4)
        assert avatar.property("speakerLevel") == pytest.approx(0.7)
    bridge.status.handle("assistant.state_changed", {"state": "listening"})
    bridge.status.handle("gestures.state", {"active": True, "hand_visible": True})
    bridge.status.handle("gestures.fired", {"gesture": "pinch"})
    qtbot.wait(60)
    assert avatar.property("handVisible") is True
    assert avatar.property("gestureSerial") == 1
    window.hide()
    qtbot.wait(50)
    hidden_phase = avatar.property("phase")
    qtbot.wait(80)
    assert avatar.property("phase") == hidden_phase
    window.show()
    qtbot.wait(80)
    assert avatar.property("phase") != hidden_phase
    bridge.settings._values["appearance"]["reduce_motion"] = True
    bridge.settings.changed.emit()
    qtbot.wait(100)
    phase = avatar.property("phase")
    qtbot.wait(110)
    assert avatar.property("phase") == phase
    bridge.status.handle("assistant.state_changed", {"state": "listening"})
    bridge.status.handle("audio.level", {"source": "mic", "level": 0.8})
    qtbot.wait(30)
    assert avatar.property("mode") == "listening"
    assert avatar.property("micLevel") == pytest.approx(0.8)
    assert _qml_messages(qtlog) == []


def test_approval_buttons_still_require_explicit_clicks(desktop, qtbot, qtlog):
    window, bridge = desktop
    window.resize(1460, 900)
    request = {
        "id": "ui-review",
        "risk": 3,
        "allowed_origins": ["desktop"],
        "expires_at": "2099-01-01T00:00:00Z",
        "allow_scope": "",
        "preview": {
            "title": "Review a test action",
            "summary": "No action will run.",
            "fields": [],
            "warning": "",
        },
    }
    bridge.confirmations.handle("confirmation.requested", {"request": request})
    qtbot.wait(350)
    assert not any(a[0] == "confirm" for a in bridge.actions)
    for label, approve in (("Confirm", True), ("Cancel", False)):
        button = next(
            i
            for i in window.findChildren(QQuickItem)
            if i.property("text") == label
            and i.isVisible()
            and i.metaObject().indexOfSignal("clicked()") >= 0
        )
        _click(button)
        assert bridge.actions[-1] == ("confirm", "ui-review", approve)
    assert _qml_messages(qtlog) == []
