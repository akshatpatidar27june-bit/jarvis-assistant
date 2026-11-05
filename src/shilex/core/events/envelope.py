"""Event envelope and payload base class.

Payload models live next to the subsystem that owns them (tasks, safety, ai…);
this module only defines the shared contract. Every payload is a pydantic model
so events serialise to JSON for future remote clients (phone dashboard).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, ClassVar

from pydantic import BaseModel, ConfigDict

from shilex.core.ids import new_id
from shilex.version import EVENT_SCHEMA_VERSION


class EventPayload(BaseModel):
    """Base for all event payloads. Subclasses set a unique dotted ``event_type``."""

    model_config = ConfigDict(frozen=True)

    event_type: ClassVar[str] = ""
    # High-frequency events may be dropped/coalesced by slow subscribers.
    lossy: ClassVar[bool] = False


@dataclass(frozen=True)
class Event:
    type: str
    seq: int
    payload: EventPayload
    source: str = "core"
    correlation_id: str | None = None
    id: str = field(default_factory=lambda: new_id("evt"))
    ts: datetime = field(default_factory=lambda: datetime.now(UTC))
    schema_version: int = EVENT_SCHEMA_VERSION

    def to_json_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "type": self.type,
            "seq": self.seq,
            "ts": self.ts.isoformat(),
            "source": self.source,
            "correlation_id": self.correlation_id,
            "schema_version": self.schema_version,
            "payload": self.payload.model_dump(mode="json"),
        }
