"""Bridge between the Qt UI thread and the core runtime thread.

* Core events arrive on the core thread and are re-emitted as a queued Qt
  signal, then dispatched to view models on the UI thread.
* QML calls slots here; each slot schedules a gateway command on the core
  loop and (optionally) hands the result back to the UI thread.
"""

from __future__ import annotations

import concurrent.futures
import logging
from collections.abc import Callable, Coroutine
from pathlib import Path
from typing import Any, TypeVar

from PySide6.QtCore import QCoreApplication, QObject, Qt, QUrl, Signal, Slot
from PySide6.QtGui import QGuiApplication

from shilex.app.gateway import CommandGateway
from shilex.app.runtime import CoreRuntime, RuntimeStoppedError
from shilex.core.errors import ShilexError
from shilex.core.events import Event
from shilex.integrations.google.auth import OAuthClient
from shilex.ui.bridge.desktop_utilities import DesktopUtilitiesBridge
from shilex.ui.bridge.page_slots import PageSlots
from shilex.ui.viewmodels.base import EventHandler
from shilex.ui.viewmodels.conversation import NoticeViewModel, TranscriptModel
from shilex.ui.viewmodels.mail import OpenMailViewModel
from shilex.ui.viewmodels.pages import (
    ConnectionsViewModel,
    ContactsViewModel,
    DashboardViewModel,
    DiagnosticsViewModel,
    GoogleAccountsViewModel,
    MemoryViewModel,
    RemoteViewModel,
    RoutinesViewModel,
    SettingsViewModel,
    SetupViewModel,
)
from shilex.ui.viewmodels.status import StatusViewModel
from shilex.ui.viewmodels.tasks import ConfirmationsViewModel, TasksViewModel

log = logging.getLogger(__name__)
T = TypeVar("T")

_SNAPSHOT_TRIGGERS = {"settings.changed", "connector.changed", "update.status"}


class CoreBridge(QObject, PageSlots):
    navigate = Signal(int, str)  # page index, settings section ("" = none)
    rehearsalFinished = Signal(str)
    _event = Signal(str, dict)
    _run_on_ui = Signal(object)

    def __init__(self, runtime: CoreRuntime) -> None:
        super().__init__()
        self._runtime = runtime
        self.status = StatusViewModel()
        self.transcript = TranscriptModel()
        self.notices = NoticeViewModel()
        self.tasks = TasksViewModel()
        self.confirmations = ConfirmationsViewModel()
        self.dashboard = DashboardViewModel()
        self.connections = ConnectionsViewModel()
        self.diagnostics = DiagnosticsViewModel()
        self.settings = SettingsViewModel()
        self.memory = MemoryViewModel()
        self.contacts = ContactsViewModel()
        self.setup = SetupViewModel()
        self.remote = RemoteViewModel()
        self.googleAccounts = GoogleAccountsViewModel()
        self.openMail = OpenMailViewModel()
        self.routines = RoutinesViewModel()
        self._handlers: list[EventHandler] = [
            self.status,
            self.transcript,
            self.notices,
            self.tasks,
            self.confirmations,
            self.dashboard,
            self.connections,
            self.diagnostics,
            self.settings,
            self.memory,
            self.contacts,
            self.setup,
            self.remote,
            self.googleAccounts,
            self.openMail,
            self.routines,
        ]
        self._event.connect(self._dispatch, Qt.ConnectionType.QueuedConnection)
        self._run_on_ui.connect(lambda fn: fn(), Qt.ConnectionType.QueuedConnection)
        self.utilities = DesktopUtilitiesBridge(self)
        runtime.subscribe(self._from_core)
        self.refreshSnapshot()
        self.refreshDevices()
        self.refreshMemory("")
        self.refreshSetup()

    # -- core -> UI -----------------------------------------------------------

    def _from_core(self, event: Event) -> None:  # core thread
        self._event.emit(event.type, event.to_json_dict()["payload"])

    def _dispatch(self, event_type: str, payload: dict[str, Any]) -> None:  # UI thread
        self.utilities.handle(event_type, payload)
        for handler in self._handlers:
            try:
                handler.handle(event_type, payload)
            except Exception:
                log.exception("view model failed on %s", event_type)
        if event_type == "ui.navigate":
            self.navigate.emit(int(payload["page"]), str(payload.get("section", "")))
        if event_type == "memory.changed":
            self.refreshMemory(self.memory.property("query"))
        if event_type == "routines.changed":
            self.refreshRoutines()
        if event_type in ("connector.changed", "settings.changed"):
            self.refreshSetup()
            self.refreshRemote()
            self.refreshGoogleAccounts()
        if event_type == "notice" and "paired" in str(payload.get("message", "")):
            self.remote.clear_pairing()  # the QR was used; hide it
            self.refreshRemote()
        if event_type in (
            "contacts.synced",
            "contacts.changed",
            "connector.changed",
            "settings.changed",
        ):
            self.refreshContacts(self.contacts.property("query"))
        if event_type in _SNAPSHOT_TRIGGERS or (
            event_type == "connection.state_changed" and payload.get("service") == "ai"
        ):
            self.refreshSnapshot()

    def _call(
        self,
        command: Callable[[CommandGateway], Coroutine[Any, Any, T]],
        on_done: Callable[[T], None] | None = None,
        on_error: Callable[[str], None] | None = None,
    ) -> None:
        try:
            future = self._runtime.submit(command)
        except RuntimeStoppedError:
            log.debug("ignoring UI command during shutdown")
            if on_error is not None:
                on_error("The assistant has stopped.")
            return

        def done(f: concurrent.futures.Future[T]) -> None:  # core thread
            try:
                result = f.result()
            except Exception as exc:
                log.exception("command failed")
                message = f"Something went wrong ({type(exc).__name__})."
                if on_error is None:
                    self._run_on_ui.emit(lambda: self.notices.post("error", message))
                else:
                    self._run_on_ui.emit(lambda: on_error(message))
                return
            if on_done is not None:
                self._run_on_ui.emit(lambda: on_done(result))

        future.add_done_callback(done)

    # -- slots for QML -------------------------------------------------------------

    @Slot()
    def refreshSnapshot(self) -> None:
        def apply(snapshot: dict[str, Any]) -> None:
            for handler in (self.status, self.tasks, self.confirmations, self.settings):
                handler.apply_snapshot(snapshot)
            self.connections.set_connectors(snapshot["connectors"])
            self.transcript.load_history(snapshot.get("history", []))
            gemini = next((c for c in snapshot["connectors"] if c["id"] == "gemini"), None)
            self.status.set_needs_setup(gemini is not None and gemini["state"] == "disconnected")
            self.status.set_model(snapshot["settings"]["ai"]["model"])

        self._call(lambda g: g.snapshot(), apply)

    @Slot()
    def refreshDevices(self) -> None:
        try:
            from shilex.audio.devices import list_devices

            devices = list_devices()
        except Exception:
            log.exception("could not list audio devices")
            devices = []
        self.settings.set_devices(
            [d.name for d in devices if d.is_input], [d.name for d in devices if d.is_output]
        )

    @Slot(str)
    def sendText(self, text: str) -> None:
        self._call(lambda g: g.send_text(text))

    @Slot(QUrl)
    def setRecordingsFolder(self, folder: QUrl) -> None:
        if folder.isLocalFile():
            self.updateSetting("recordings", "folder", folder.toLocalFile())

    @Slot(str, "QVariantList")
    def runRehearsal(self, routine_id: str, steps: list[str]) -> None:
        self._call(
            lambda g: g.run_rehearsal(routine_id, steps),
            self.rehearsalFinished.emit,
            on_error=self.rehearsalFinished.emit,
        )

    @Slot()
    def toggleListening(self) -> None:
        self._call(lambda g: g.toggle_listening())

    @Slot()
    def toggleLiveScreen(self) -> None:
        self._call(lambda g: g.toggle_live_screen())

    @Slot()
    def toggleGestures(self) -> None:
        self._call(lambda g: g.toggle_gestures())

    @Slot()
    def interrupt(self) -> None:
        self._call(lambda g: g.interrupt())

    @Slot(str, bool)
    def resolveConfirmation(self, request_id: str, approve: bool) -> None:
        self._call(lambda g: g.resolve_confirmation(request_id, approve))

    @Slot(str)
    def runQuickAction(self, action_id: str) -> None:
        self._call(lambda g: g.run_quick_action(action_id))

    @Slot()
    def reconnect(self) -> None:
        self._call(lambda g: g.reconnect_ai())

    @Slot(str, str)
    def connectorConnect(self, connector_id: str, secret: str) -> None:
        self.connections.set_busy(connector_id)
        self._call(
            lambda g: g.connector_connect(connector_id, secret or None),
            lambda r: self.connections.set_result(connector_id, r.ok, r.detail),
        )

    @Slot(str)
    def connectGoogleFromFile(self, file_url: str) -> None:
        """Sign in with the OAuth client JSON downloaded from Google Cloud."""
        path = Path(QUrl(file_url).toLocalFile() or file_url)
        try:
            if path.stat().st_size > 64_000:
                raise ValueError("file too large")
            text = path.read_text(encoding="utf-8")
            OAuthClient.parse(text)
        except (OSError, ValueError, ShilexError) as exc:
            message = getattr(exc, "user_message", "That file isn't a Google OAuth client JSON.")
            self.connections.set_result("google", False, message)
            return
        self.connectorConnect("google", text)

    @Slot(str)
    def connectorDisconnect(self, connector_id: str) -> None:
        self._call(lambda g: g.connector_disconnect(connector_id))

    @Slot()
    def checkUpdates(self) -> None:
        self._call(lambda g: g.check_updates())

    @Slot()
    def installUpdate(self) -> None:
        """Restart & Update: the installer takes over once JARVIS has quit."""

        def result(problem: str) -> None:
            if problem:
                self.notices.post("warning", problem)
            else:
                QCoreApplication.quit()

        self._call(lambda g: g.install_update(), result)

    @Slot()
    def updateLater(self) -> None:
        self._call(lambda g: g.update_later())

    @Slot(str, str)
    def connectorRemoveAccount(self, connector_id: str, account: str) -> None:
        self._call(lambda g: g.connector_remove_account(connector_id, account))

    @Slot(str)
    def connectorTest(self, connector_id: str) -> None:
        self.connections.set_busy(connector_id)
        self._call(
            lambda g: g.connector_test(connector_id),
            lambda r: self.connections.set_result(connector_id, r.ok, r.detail),
        )

    @Slot()
    def runDiagnostics(self) -> None:
        self.diagnostics.set_running()

        def show(report: Any) -> None:
            self.diagnostics.set_report(
                [r.model_dump(mode="json") for r in report.results],
                report.to_text(),
                report.worst.value,
                report.created_at.strftime("%H:%M:%S"),
            )

        self._call(lambda g: g.run_diagnostics(), show)

    @Slot(str, str, "QVariant")
    def updateSetting(self, section: str, key: str, value: Any) -> None:
        def result(error: str | None) -> None:
            self.settings.set_error(error or "")
            if error:
                self.notices.post("warning", error)

        self._call(lambda g: g.update_settings(section, {key: value}), result)

    @Slot(str)
    def copyText(self, text: str) -> None:
        QGuiApplication.clipboard().setText(text)
        self.notices.post("info", "Copied to clipboard.")
