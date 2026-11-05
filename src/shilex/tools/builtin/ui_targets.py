"""Pure helpers for computer control: risk of a target, and element matching."""

from __future__ import annotations

import re

from shilex.platform.base import UiElement
from shilex.safety.risk import RiskLevel

_FINANCIAL = re.compile(
    r"\b(buy|purchase|pay|payment|checkout|place order|order now|transfer|donate|subscribe)\b", re.I
)
_DESTRUCTIVE = re.compile(
    r"\b(delete|remove|trash|erase|discard|uninstall|format|reset|clear all|empty"
    r"|sign out|log ?out|quit)\b",
    re.I,
)
_EXTERNAL = re.compile(
    r"\b(send|submit|post|publish|share|tweet|reply|forward|upload|confirm|accept"
    r"|agree|allow|invite|schedule|book)\b",
    re.I,
)
_REF = re.compile(r"^e\d+$")
_TEXT_ROLES = {"textfield", "textarea", "combobox", "searchfield"}


def label_risk(label: str) -> RiskLevel:
    if _FINANCIAL.search(label):
        return RiskLevel.FINANCIAL
    if _DESTRUCTIVE.search(label):
        return RiskLevel.DESTRUCTIVE
    if _EXTERNAL.search(label):
        return RiskLevel.EXTERNAL_COMMS
    return RiskLevel.LOCAL_CHANGE


def key_risk(combo: str) -> RiskLevel:
    keys = {p.strip().lower() for p in combo.split("+")}
    if {"cmd", "q"} <= keys or ({"cmd"} & keys and keys & {"delete", "backspace"}):
        return RiskLevel.DESTRUCTIVE
    if keys & {"return", "enter"}:
        return RiskLevel.EXTERNAL_COMMS  # Enter sends messages / submits forms
    return RiskLevel.LOCAL_CHANGE


def _norm(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", text.lower()).split())


def find_element(
    elements: list[UiElement], target: str, role: str | None = None
) -> tuple[list[UiElement], bool]:
    """Returns (matches, exact). Ref lookups and exact labels win over partial ones."""
    pool = [e for e in elements if e.enabled and (role is None or e.role == role.lower())]
    if _REF.match(target.strip()):
        return [e for e in pool if e.ref == target.strip()], True
    wanted = _norm(target)
    exact = [e for e in pool if _norm(e.label) == wanted]
    if exact:
        return exact, True
    return [e for e in pool if wanted and wanted in _norm(e.label)], False
