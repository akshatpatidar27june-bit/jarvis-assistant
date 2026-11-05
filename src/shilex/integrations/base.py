"""Connector contract for external services (AI, Gmail, Calendar, WhatsApp…).

A connector reports its own status and exposes connect / disconnect / test.
Connecting a service is separate from signing into this app; Google and
Microsoft services must use OAuth, never a password.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from typing import ClassVar, Protocol

from shilex.core.events import EventBus, EventPayload


class ConnectorState(StrEnum):
    CONNECTED = "connected"
    DISCONNECTED = "disconnected"
    NEEDS_ATTENTION = "needs_attention"
    UNAVAILABLE = "unavailable"  # not built yet / not supported here


@dataclass(frozen=True)
class ConnectorStatus:
    id: str
    name: str
    description: str
    state: ConnectorState
    detail: str = ""
    can_connect: bool = False
    can_disconnect: bool = False
    can_test: bool = False
    connect_kind: str = ""  # "api_key" | "oauth" | "pairing" | ""
    accounts: tuple[str, ...] = ()  # connected accounts, when a service has several


@dataclass(frozen=True)
class TestOutcome:
    ok: bool
    detail: str


class ConnectorChanged(EventPayload):
    event_type: ClassVar[str] = "connector.changed"
    connector_id: str


class Connector(Protocol):
    id: str

    def status(self) -> ConnectorStatus: ...
    async def connect(self, secret: str | None = None) -> TestOutcome: ...
    async def disconnect(self) -> None: ...
    async def test(self) -> TestOutcome: ...


class ConnectorRegistry:
    def __init__(self, bus: EventBus) -> None:
        self._bus = bus
        self._connectors: dict[str, Connector] = {}

    def register(self, connector: Connector) -> None:
        if connector.id in self._connectors:
            raise ValueError(f"duplicate connector {connector.id}")
        self._connectors[connector.id] = connector

    def get(self, connector_id: str) -> Connector:
        return self._connectors[connector_id]

    def statuses(self) -> list[ConnectorStatus]:
        return [c.status() for c in self._connectors.values()]

    def notify_changed(self, connector_id: str) -> None:
        self._bus.publish(ConnectorChanged(connector_id=connector_id))


class PlannedConnector:
    """Honest placeholder for a service scheduled in a later milestone."""

    def __init__(self, connector_id: str, name: str, description: str, when: str) -> None:
        self.id = connector_id
        self._status = ConnectorStatus(
            id=connector_id,
            name=name,
            description=description,
            state=ConnectorState.UNAVAILABLE,
            detail=f"Planned for {when}",
        )

    def status(self) -> ConnectorStatus:
        return self._status

    async def connect(self, secret: str | None = None) -> TestOutcome:
        return TestOutcome(False, self._status.detail)

    async def disconnect(self) -> None:
        return None

    async def test(self) -> TestOutcome:
        return TestOutcome(False, self._status.detail)
