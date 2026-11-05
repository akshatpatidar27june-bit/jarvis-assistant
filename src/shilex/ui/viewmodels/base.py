"""Small helpers for QML-facing view models.

View models hold no business logic: they translate core events (plain JSON
dicts, the same shape a phone client would receive) into bindable properties.
"""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Property, Signal


def prop(name: str, type_: Any, notify: Signal) -> Property:
    """Read-only QML property backed by ``self._<name>``."""
    return Property(type_, lambda self: getattr(self, f"_{name}"), notify=notify)


class EventHandler:
    def handle(self, event_type: str, payload: dict[str, Any]) -> None:
        return None

    def apply_snapshot(self, snapshot: dict[str, Any]) -> None:
        return None
