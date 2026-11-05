from enum import StrEnum

import pytest
from pydantic import BaseModel, Field

from shilex.safety.risk import RiskLevel
from shilex.tools.registry import ToolRegistry
from shilex.tools.schema_export import export_parameters
from shilex.tools.spec import ToolSpec
from tests.fakes.tools import SentLog, echo_spec, send_spec


class Mode(StrEnum):
    UP = "up"
    DOWN = "down"


class Inner(BaseModel):
    name: str


class Complex(BaseModel):
    mode: Mode
    level: int = Field(ge=0, le=100, description="Percent")
    note: str | None = None
    items: list[Inner] = []


def test_export_inlines_refs_and_collapses_optional():
    schema = export_parameters(Complex)
    props = schema["properties"]
    assert props["mode"]["enum"] == ["up", "down"]
    assert props["level"] == {
        "type": "integer",
        "minimum": 0,
        "maximum": 100,
        "description": "Percent",
    }
    assert props["note"]["nullable"] is True and props["note"]["type"] == "string"
    assert props["items"]["items"]["properties"]["name"]["type"] == "string"
    assert "$defs" not in str(schema) and "title" not in str(schema)
    assert schema["required"] == ["mode", "level"]


def test_registry_rejects_duplicates_and_tracks_revision():
    reg = ToolRegistry()
    reg.register(echo_spec())
    rev = reg.revision
    with pytest.raises(ValueError):
        reg.register(echo_spec())
    reg.register(send_spec(SentLog()))
    assert reg.revision == rev + 1
    assert [d.name for d in reg.model_declarations()] == ["echo", "send_message"]
    reg.unregister("test.echo")
    assert reg.resolve_model_call("echo") is None


def test_spec_validation():
    good = echo_spec()
    with pytest.raises(ValueError):
        ToolSpec(**{**good.__dict__, "id": "noNamespace"})
    with pytest.raises(ValueError):
        ToolSpec(**{**good.__dict__, "risk": RiskLevel.DESTRUCTIVE})  # needs a preview


async def test_health_defaults_ok():
    reg = ToolRegistry()
    reg.register(echo_spec())
    health = await reg.health()
    assert health["test.echo"].state == "ok"
