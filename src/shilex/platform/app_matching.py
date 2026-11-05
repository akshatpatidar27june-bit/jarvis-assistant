"""Resolve a spoken application name to installed apps (platform-independent).

Users say "Chrome", "VS Code", "premiere" or "whatsapp". We normalise names,
apply aliases, then score with fuzzy matching. When two candidates are close
we report ambiguity instead of guessing — except for multiple versions of the
same product, where the newest version wins.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Generic, Protocol, TypeVar

from rapidfuzz import fuzz

BUILTIN_ALIASES: Mapping[str, str] = {
    "chrome": "google chrome",
    "youtube music": "yt music",
    "vs code": "visual studio code",
    "vscode": "visual studio code",
    "code": "visual studio code",
    "premiere": "adobe premiere pro",
    "premiere pro": "adobe premiere pro",
    "after effects": "adobe after effects",
    "photoshop": "adobe photoshop",
    "illustrator": "adobe illustrator",
    "lightroom": "adobe lightroom classic",
    "word": "microsoft word",
    "excel": "microsoft excel",
    "powerpoint": "microsoft powerpoint",
    "outlook": "microsoft outlook",
    "teams": "microsoft teams",
    "settings": "system settings",
    "explorer": "file explorer",
}

_YEAR_OR_VERSION = re.compile(r"\s+(?:(?:19|20)\d{2}|v?\d+(?:\.\d+)*)$")
_NON_WORD = re.compile(r"[^\w\s]+")
_MIN_SCORE = 85.0
_CLEAR_MARGIN = 8.0


class Named(Protocol):
    @property
    def name(self) -> str: ...


T = TypeVar("T", bound=Named)


class MatchKind(StrEnum):
    FOUND = "found"
    AMBIGUOUS = "ambiguous"
    NOT_FOUND = "not_found"


@dataclass(frozen=True)
class MatchResult(Generic[T]):
    kind: MatchKind
    best: T | None = None
    candidates: tuple[T, ...] = ()


def normalise(name: str) -> str:
    name = name.lower().removesuffix(".app").removesuffix(".lnk")
    name = _NON_WORD.sub(" ", name)
    return " ".join(name.split())


def base_name(name: str) -> str:
    """Strip a trailing year/version: 'adobe premiere pro 2026' -> 'adobe premiere pro'."""
    return _YEAR_OR_VERSION.sub("", normalise(name))


def _version_key(name: str) -> tuple[int, ...]:
    match = _YEAR_OR_VERSION.search(normalise(name))
    if not match:
        return (0,)
    return tuple(int(p) for p in re.findall(r"\d+", match.group()))


def match_app(
    query: str,
    items: Sequence[T],
    aliases: Mapping[str, str] | None = None,
) -> MatchResult[T]:
    q = normalise(query)
    if not q or not items:
        return MatchResult(MatchKind.NOT_FOUND)
    user_aliases = {normalise(k): normalise(v) for k, v in (aliases or {}).items()}
    alias_table = {**BUILTIN_ALIASES, **user_aliases}
    targets = {q, alias_table.get(q, q)}

    exact = [i for i in items if normalise(i.name) in targets or base_name(i.name) in targets]
    if exact:
        return _pick(exact)

    scored = sorted(
        ((max(_score(t, i.name) for t in targets), i) for i in items),
        key=lambda pair: pair[0],
        reverse=True,
    )
    good = [(s, i) for s, i in scored if s >= _MIN_SCORE]
    if not good:
        return MatchResult(MatchKind.NOT_FOUND, candidates=tuple(i for _, i in scored[:3]))
    top_score = good[0][0]
    close = [i for s, i in good if top_score - s < _CLEAR_MARGIN]
    return _pick(close)


def _score(query: str, name: str) -> float:
    n, b = normalise(name), base_name(name)
    words = n.split()
    if query in words or n.startswith(query + " "):
        return 92.0
    if len(query) >= 4 and any(w.startswith(query) for w in words):
        return 88.0  # "premier" -> "Adobe Premiere Pro"
    # Whole-string similarity only: partial matching ranks "adobe photoshop"
    # close to "adobe premiere pro" because of the shared vendor prefix.
    return max(fuzz.ratio(query, n), fuzz.ratio(query, b), fuzz.token_sort_ratio(query, b))


def _pick(candidates: Sequence[T]) -> MatchResult[T]:
    unique = list({id(c): c for c in candidates}.values())
    if len(unique) == 1:
        return MatchResult(MatchKind.FOUND, unique[0], (unique[0],))
    # Several versions of one product: prefer the newest.
    if len({base_name(c.name) for c in unique}) == 1:
        newest = max(unique, key=lambda c: _version_key(c.name))
        return MatchResult(MatchKind.FOUND, newest, tuple(unique))
    return MatchResult(MatchKind.AMBIGUOUS, None, tuple(unique[:5]))
