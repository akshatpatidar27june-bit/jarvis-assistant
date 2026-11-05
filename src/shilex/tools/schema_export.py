"""Convert pydantic input models into a portable JSON Schema subset.

Realtime providers accept slightly different schema dialects. We emit a
conservative subset (no $ref, no titles, no defaults objects) that every
provider adapter can consume or map further.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel

_KEEP = {
    "type",
    "description",
    "properties",
    "required",
    "enum",
    "items",
    "minimum",
    "maximum",
    "minLength",
    "maxLength",
    "minItems",
    "maxItems",
    "format",
    "anyOf",
    "nullable",
}


def export_parameters(model: type[BaseModel]) -> dict[str, Any]:
    raw = model.model_json_schema()
    defs = raw.get("$defs", {})
    cleaned: dict[str, Any] = _clean(raw, defs)
    cleaned.setdefault("type", "object")
    cleaned.setdefault("properties", {})
    return cleaned


def _clean(node: Any, defs: dict[str, Any]) -> Any:
    if isinstance(node, list):
        return [_clean(n, defs) for n in node]
    if not isinstance(node, dict):
        return node
    if "$ref" in node:
        target = defs[node["$ref"].split("/")[-1]]
        merged = {**target, **{k: v for k, v in node.items() if k != "$ref"}}
        return _clean(merged, defs)
    if "const" in node and "enum" not in node:
        node = {**node, "enum": [node["const"]]}
    # Optional[X] arrives as anyOf [X, null]: collapse to X + nullable.
    any_of = node.get("anyOf")
    if isinstance(any_of, list):
        non_null = [s for s in any_of if s.get("type") != "null"]
        if len(non_null) == 1 and len(non_null) < len(any_of):
            collapsed = {**non_null[0], "nullable": True}
            if "description" in node:
                collapsed["description"] = node["description"]
            return _clean(collapsed, defs)
    out: dict[str, Any] = {}
    for key, value in node.items():
        if key not in _KEEP:
            continue
        if key == "properties":
            out[key] = {name: _clean(sub, defs) for name, sub in value.items()}
        else:
            out[key] = _clean(value, defs)
    return out
