from types import SimpleNamespace

from shilex.platform.macos import login_item
from shilex.ui.menu_bar import MenuBar
from shilex.ui.viewmodels.status import StatusViewModel
from shilex.ui.viewmodels.tasks import ConfirmationsViewModel


class Calls:
    def __init__(self):
        self.mic = 0

    def toggleListening(self):
        self.mic += 1

    def toggleLiveScreen(self):
        pass


def test_menu_reflects_mic_connection_and_approvals(qapp):
    calls = Calls()
    bridge = SimpleNamespace(
        status=StatusViewModel(),
        confirmations=ConfirmationsViewModel(),
        toggleListening=calls.toggleListening,
        toggleLiveScreen=calls.toggleLiveScreen,
    )
    shown = []
    bar = MenuBar(qapp, bridge, lambda: shown.append(True))
    assert bar._mic.text() == "Turn Mic On" and not bar._approvals.isVisible()

    bridge.status.handle("conversation.activity", {"activity": "listening_on"})
    bridge.status.handle("connection.state_changed", {"service": "ai", "state": "connected"})
    assert bar._mic.text() == "Turn Mic Off"
    assert "Connected" in bar._status.text() and "Mic on" in bar._status.text()

    request = {
        "id": "c1",
        "tool_id": "t",
        "risk": "external_comms",
        "state": "pending",
        "preview": {"title": "Send", "fields": []},
        "allowed_origins": ["desktop"],
    }
    bridge.confirmations.handle("confirmation.requested", {"request": request})
    assert bar._approvals.isVisible() and "1 approval waiting" in bar._approvals.text()

    bar._mic.trigger()
    bar._approvals.trigger()
    assert calls.mic == 1 and shown == [True]


def test_open_at_login_only_in_the_installed_app():
    assert not login_item.supported()  # tests run from source
    assert login_item.is_enabled() is False
    assert "installed Mac app" in login_item.set_enabled(True)
