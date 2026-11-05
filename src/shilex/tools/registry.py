"""Dynamic registry of available tools."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from shilex.tools.features import groups_of
from shilex.tools.schema_export import export_parameters
from shilex.tools.spec import HealthState, ToolHealth, ToolSpec

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class ModelToolDeclaration:
    """Provider-neutral function declaration."""

    name: str
    description: str
    parameters: dict[str, Any]


class ToolRegistry:
    def __init__(self) -> None:
        self._by_id: dict[str, ToolSpec] = {}
        self._by_model_name: dict[str, ToolSpec] = {}
        self._revision = 0
        self._disabled: frozenset[str] = frozenset()

    def set_disabled(self, features: frozenset[str]) -> None:
        """Hide whole feature groups (Settings → Connections & features)."""
        if features != self._disabled:
            self._disabled = features
            self._revision += 1

    def _enabled(self, spec: ToolSpec) -> bool:
        return not groups_of(spec.id) & self._disabled

    @property
    def revision(self) -> int:
        """Increments on every change so providers know to re-declare tools."""
        return self._revision

    def register(self, spec: ToolSpec) -> None:
        if spec.id in self._by_id:
            raise ValueError(f"duplicate tool id {spec.id}")
        if spec.model_name in self._by_model_name:
            raise ValueError(f"duplicate model name {spec.model_name}")
        self._by_id[spec.id] = spec
        self._by_model_name[spec.model_name] = spec
        self._revision += 1

    def unregister(self, tool_id: str) -> None:
        spec = self._by_id.pop(tool_id, None)
        if spec is not None:
            self._by_model_name.pop(spec.model_name, None)
            self._revision += 1

    def get(self, tool_id: str) -> ToolSpec | None:
        spec = self._by_id.get(tool_id)
        return spec if spec is not None and self._enabled(spec) else None

    def resolve_model_call(self, model_name: str) -> ToolSpec | None:
        """Only model-visible tools are callable by the model."""
        spec = self._by_model_name.get(model_name)
        if spec is None or not spec.model_visible or not self._enabled(spec):
            return None
        return spec

    def all(self) -> list[ToolSpec]:
        return sorted(self._by_id.values(), key=lambda s: s.id)

    def model_declarations(self) -> list[ModelToolDeclaration]:
        return [
            ModelToolDeclaration(s.model_name, s.description, export_parameters(s.input_model))
            for s in self.all()
            if s.model_visible and self._enabled(s)
        ]

    async def health(self) -> dict[str, ToolHealth]:
        results: dict[str, ToolHealth] = {}
        for spec in self.all():
            if spec.health is None:
                results[spec.id] = ToolHealth(HealthState.OK)
                continue
            try:
                results[spec.id] = await spec.health()
            except Exception as exc:
                log.exception("health check failed for %s", spec.id)
                results[spec.id] = ToolHealth(HealthState.UNAVAILABLE, type(exc).__name__)
        return results
