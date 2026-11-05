"""Dashboard, Connections, Diagnostics and Settings view models."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import QObject, Signal

from shilex.ui.viewmodels.base import EventHandler, prop


class DashboardViewModel(QObject, EventHandler):
    changed = Signal()

    cpu = prop("cpu", float, changed)
    memory = prop("memory", float, changed)
    battery = prop("battery", float, changed)  # -1 when unknown
    onAcPower = prop("onAcPower", bool, changed)
    networkUp = prop("networkUp", bool, changed)
    cpuHistory = prop("cpuHistory", "QVariantList", changed)
    mailConnected = prop("mailConnected", bool, changed)
    mailUnread = prop("mailUnread", int, changed)
    mailLatest = prop("mailLatest", "QVariantList", changed)
    mailAccounts = prop("mailAccounts", "QVariantList", changed)
    calendarConnected = prop("calendarConnected", bool, changed)
    upcoming = prop("upcoming", "QVariantList", changed)
    todayTasks = prop("todayTasks", "QVariantList", changed)
    inboxCount = prop("inboxCount", int, changed)

    def __init__(self) -> None:
        super().__init__()
        self._cpu = 0.0
        self._memory = 0.0
        self._battery = -1.0
        self._onAcPower = False
        self._networkUp = True
        self._cpuHistory: list[float] = []
        self._mailConnected = False
        self._mailUnread = 0
        self._mailLatest: list[dict[str, object]] = []
        self._mailAccounts: list[str] = []
        self._calendarConnected = False
        self._upcoming: list[dict[str, str]] = []
        self._todayTasks: list[dict[str, object]] = []
        self._inboxCount = 0

    def handle(self, event_type: str, payload: dict[str, Any]) -> None:
        if event_type == "todos.summary":
            self._todayTasks = list(payload["today"])
            self._inboxCount = payload["inbox"]
            self.changed.emit()
            return
        if event_type == "calendar.summary":
            self._calendarConnected = payload["connected"]
            self._upcoming = list(payload["events"])
            self.changed.emit()
            return
        if event_type == "mail.summary":
            self._mailConnected = payload["connected"]
            self._mailUnread = payload["unread"]
            self._mailLatest = list(payload["latest"])
            self._mailAccounts = list(payload.get("accounts", []))
            self.changed.emit()
            return
        if event_type != "system.metrics":
            return
        self._cpu = payload["cpu_percent"]
        self._memory = payload["memory_percent"]
        battery = payload["battery_percent"]
        self._battery = -1.0 if battery is None else float(battery)
        self._onAcPower = bool(payload["on_ac_power"])
        self._networkUp = payload["network_up"]
        self._cpuHistory = [*self._cpuHistory[-29:], self._cpu]
        self.changed.emit()


class ConnectionsViewModel(QObject, EventHandler):
    changed = Signal()

    connectors = prop("connectors", "QVariantList", changed)
    busyId = prop("busyId", str, changed)
    lastResult = prop("lastResult", "QVariantMap", changed)

    def __init__(self) -> None:
        super().__init__()
        self._connectors: list[dict[str, Any]] = []
        self._busyId = ""
        self._lastResult: dict[str, Any] = {}

    def set_connectors(self, connectors: list[dict[str, Any]]) -> None:
        self._connectors = connectors
        self.changed.emit()

    def set_busy(self, connector_id: str) -> None:
        self._busyId = connector_id
        self.changed.emit()

    def set_result(self, connector_id: str, ok: bool, detail: str) -> None:
        self._busyId = ""
        self._lastResult = {"id": connector_id, "ok": ok, "detail": detail}
        self.changed.emit()


class DiagnosticsViewModel(QObject, EventHandler):
    changed = Signal()

    running = prop("running", bool, changed)
    results = prop("results", "QVariantList", changed)
    reportText = prop("reportText", str, changed)
    worst = prop("worst", str, changed)
    generatedAt = prop("generatedAt", str, changed)

    def __init__(self) -> None:
        super().__init__()
        self._running = False
        self._results: list[dict[str, Any]] = []
        self._reportText = ""
        self._worst = ""
        self._generatedAt = ""

    def set_running(self) -> None:
        self._running = True
        self.changed.emit()

    def set_report(self, results: list[dict[str, Any]], text: str, worst: str, at: str) -> None:
        self._running = False
        self._results, self._reportText, self._worst, self._generatedAt = results, text, worst, at
        self.changed.emit()


class SettingsViewModel(QObject, EventHandler):
    changed = Signal()

    values = prop("values", "QVariantMap", changed)
    inputDevices = prop("inputDevices", "QVariantList", changed)
    outputDevices = prop("outputDevices", "QVariantList", changed)
    quickActions = prop("quickActions", "QVariantList", changed)
    update = prop("update", "QVariantMap", changed)
    profile = prop("profile", "QVariantMap", changed)
    error = prop("error", str, changed)

    def __init__(self) -> None:
        super().__init__()
        self._values: dict[str, Any] = {}
        self._inputDevices: list[str] = []
        self._outputDevices: list[str] = []
        self._quickActions: list[dict[str, Any]] = []
        self._update: dict[str, Any] = {}
        self._profile: dict[str, Any] = {}
        self._error = ""

    def apply_snapshot(self, snapshot: dict[str, Any]) -> None:
        self._values = snapshot["settings"]
        self._quickActions = snapshot["quick_actions"]
        self._update = {k: v for k, v in snapshot["update"].items() if k != "available"}
        self._profile = snapshot["profile"]
        self.changed.emit()

    def set_devices(self, inputs: list[str], outputs: list[str]) -> None:
        self._inputDevices, self._outputDevices = inputs, outputs
        self.changed.emit()

    def set_error(self, error: str) -> None:
        self._error = error
        self.changed.emit()


class MemoryViewModel(QObject, EventHandler):
    changed = Signal()

    items = prop("items", "QVariantList", changed)
    query = prop("query", str, changed)
    error = prop("error", str, changed)

    def __init__(self) -> None:
        super().__init__()
        self._items: list[dict[str, Any]] = []
        self._query = ""
        self._error = ""

    def set_items(self, query: str, items: list[dict[str, Any]]) -> None:
        self._query, self._items = query, items
        self.changed.emit()

    def set_error(self, error: str) -> None:
        self._error = error
        self.changed.emit()


class ContactsViewModel(QObject, EventHandler):
    changed = Signal()

    items = prop("items", "QVariantList", changed)
    query = prop("query", str, changed)
    googleTotal = prop("googleTotal", int, changed)
    syncedAt = prop("syncedAt", str, changed)
    problem = prop("problem", str, changed)
    googleConnected = prop("googleConnected", bool, changed)
    enabled = prop("enabled", bool, changed)

    def __init__(self) -> None:
        super().__init__()
        self._enabled = True
        self._items: list[dict[str, Any]] = []
        self._query = ""
        self._googleTotal = 0
        self._syncedAt = ""
        self._problem = ""
        self._googleConnected = False

    def set_overview(self, query: str, overview: dict[str, Any]) -> None:
        self._query = query
        self._enabled = overview["enabled"]
        self._items = overview["items"]
        self._googleTotal = overview["google_total"]
        self._syncedAt = overview["synced_at"]
        self._problem = overview["problem"]
        self._googleConnected = overview["google_connected"]
        self.changed.emit()

    def handle(self, event_type: str, payload: dict[str, Any]) -> None:
        return  # the bridge re-queries on contacts.* and settings events


class SetupViewModel(QObject, EventHandler):
    """First-run setup and the permissions list in Settings."""

    changed = Signal()

    needed = prop("needed", bool, changed)
    gemini = prop("gemini", bool, changed)
    google = prop("google", bool, changed)
    permissions = prop("permissions", "QVariantList", changed)
    allGranted = prop("allGranted", bool, changed)

    def __init__(self) -> None:
        super().__init__()
        self._needed = False
        self._gemini = False
        self._google = False
        self._permissions: list[dict[str, Any]] = []
        self._allGranted = False

    def set_overview(self, overview: dict[str, Any]) -> None:
        self._needed = overview["needed"]
        self._gemini = overview["gemini"]
        self._google = overview["google"]
        self._permissions = overview["permissions"]
        self._allGranted = all(p["state"] == "granted" for p in self._permissions)
        self.changed.emit()

    def handle(self, event_type: str, payload: dict[str, Any]) -> None:
        return  # polled by the bridge while the setup screen is open


class RemoteViewModel(QObject, EventHandler):
    """Settings → Phone remote."""

    changed = Signal()

    enabled = prop("enabled", bool, changed)
    running = prop("running", bool, changed)
    connected = prop("connected", int, changed)
    address = prop("address", str, changed)
    devices = prop("devices", "QVariantList", changed)
    qr = prop("qr", str, changed)
    pairUrl = prop("pairUrl", str, changed)
    fingerprint = prop("fingerprint", str, changed)

    def __init__(self) -> None:
        super().__init__()
        self._enabled = self._running = False
        self._connected = 0
        self._address = self._qr = self._pairUrl = self._fingerprint = ""
        self._devices: list[dict[str, Any]] = []

    def set_overview(self, overview: dict[str, Any]) -> None:
        self._enabled = overview["enabled"]
        self._running = overview["running"]
        self._connected = overview["connected"]
        self._address = overview.get("address", "")
        self._devices = overview["devices"]
        if not self._running:
            self._qr = self._pairUrl = ""
        self.changed.emit()

    def set_pairing(self, info: dict[str, Any] | None) -> None:
        info = info or {}
        self._qr = info.get("qr", "")
        self._pairUrl = info.get("url", "")
        self._fingerprint = info.get("fingerprint", "")
        self.changed.emit()

    def clear_pairing(self) -> None:
        self.set_pairing(None)

    def handle(self, event_type: str, payload: dict[str, Any]) -> None:
        return  # refreshed by the bridge


class GoogleAccountsViewModel(QObject, EventHandler):
    """Settings → Connections: Google accounts and which one each service uses."""

    changed = Signal()

    emails = prop("emails", "QVariantList", changed)
    services = prop("services", "QVariantMap", changed)

    def __init__(self) -> None:
        super().__init__()
        self._emails: list[str] = []
        self._services: dict[str, Any] = {}

    def set_overview(self, overview: dict[str, Any]) -> None:
        self._emails = overview["emails"]
        self._services = overview["services"]
        self.changed.emit()

    def handle(self, event_type: str, payload: dict[str, Any]) -> None:
        return  # refreshed by the bridge


class OpenMailViewModel(QObject, EventHandler):
    """The email opened from the dashboard."""

    changed = Signal()

    mail = prop("mail", "QVariantMap", changed)
    loading = prop("loading", bool, changed)

    def __init__(self) -> None:
        super().__init__()
        self._mail: dict[str, Any] = {}
        self._loading = False

    def start(self) -> None:
        self._mail, self._loading = {}, True
        self.changed.emit()

    def set_mail(self, mail: dict[str, Any]) -> None:
        self._mail, self._loading = mail, False
        self.changed.emit()

    def clear(self) -> None:
        self._mail, self._loading = {}, False
        self.changed.emit()

    def handle(self, event_type: str, payload: dict[str, Any]) -> None:
        return


class RoutinesViewModel(QObject, EventHandler):
    """Settings → Routines."""

    changed = Signal()

    items = prop("items", "QVariantList", changed)
    error = prop("error", str, changed)

    def __init__(self) -> None:
        super().__init__()
        self._items: list[dict[str, Any]] = []
        self._error = ""

    def set_items(self, items: list[dict[str, Any]]) -> None:
        self._items, self._error = items, ""
        self.changed.emit()

    def set_error(self, error: str) -> None:
        self._error = error
        self.changed.emit()

    def handle(self, event_type: str, payload: dict[str, Any]) -> None:
        return  # the bridge re-queries on routines.changed
