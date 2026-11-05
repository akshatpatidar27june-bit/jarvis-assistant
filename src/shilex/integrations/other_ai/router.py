"""Pick the best connected AI and model for each job, by itself.

Three inputs, all at run time:
* which providers the user connected (Gemini always; Claude / OpenAI optional),
* which models each account has right now (listed live, cached for 30 minutes),
* a model guide: for each kind of job, model families in order of preference.
  A built-in guide ships with the app; a newer one is fetched daily from the
  publisher's site (models.json), so choices follow new models without a release.

The live model decides the *kind* of job (legal, medical, research…); the router
turns that into a provider and model, falls back down the list when one fails,
and adds the care rules for high-stakes topics.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import httpx

from shilex.branding import MODEL_GUIDE_URL
from shilex.core.errors import ShilexError
from shilex.integrations.other_ai.client import SYSTEM, OtherAI, has_word

log = logging.getLogger(__name__)

MODELS_TTL_S = 30 * 60
NO_QUOTA_S = 6 * 3600  # a model this account has no quota for is skipped for a while
BUSY_S = 10 * 60  # an overloaded or timed-out model is skipped for a while (unless it's the last)
# Screen steps come every few seconds: don't wait a minute for one busy model.
STEP_TIMEOUT_S = {"computer": 15.0}
GUIDE_TTL_S = 24 * 3600
KINDS = (
    "legal", "medical", "finance", "writing", "research", "reasoning", "coding",
    "summarize", "translate", "general", "computer",
)  # fmt: skip

# Kind -> "provider:family" in order of preference. A family is a word in the model id.
DEFAULT_GUIDE: dict[str, list[str]] = {
    "legal": ["claude:opus", "openai:gpt-", "claude:sonnet", "gemini:pro"],
    "medical": ["claude:opus", "openai:gpt-", "gemini:pro", "claude:sonnet"],
    "finance": ["openai:gpt-", "claude:opus", "gemini:pro", "claude:sonnet"],
    "writing": ["claude:sonnet", "claude:opus", "openai:gpt-", "gemini:pro"],
    "research": ["openai:gpt-", "claude:sonnet", "gemini:pro"],
    "reasoning": ["openai:gpt-", "claude:opus", "gemini:pro", "claude:sonnet"],
    "coding": ["claude:sonnet", "openai:gpt-", "gemini:pro"],
    "summarize": ["gemini:flash", "claude:haiku", "openai:mini", "gemini:pro"],
    "translate": ["gemini:pro", "openai:gpt-", "claude:sonnet"],
    "general": ["gemini:flash", "openai:gpt-", "claude:sonnet", "gemini:pro"],
    # Operating the screen: fast vision models first (a step every few seconds).
    "computer": ["gemini:flash", "claude:sonnet", "openai:gpt-", "gemini:pro"],
}

# Care rules for high-stakes topics: told to the expert model, and said to the user.
CARE = {
    "legal": (
        "Draft for India unless another country is given. Use [PLACEHOLDERS] for missing "
        "names, dates and amounts and list what must be filled in. Don't invent laws or "
        "case citations.",
        "This is an AI draft, not legal advice. Have it reviewed by a lawyer before "
        "sending or signing.",
    ),
    "medical": (
        "Be careful and evidence-based. Give general information, not a diagnosis. Name "
        "red-flag symptoms that need urgent care. No prescription doses.",
        "General information, not a diagnosis. Please consult a doctor; in an emergency "
        "call 108 or 112.",
    ),
    "finance": (
        "Give general information with Indian context unless told otherwise. No buy/sell "
        "recommendations for specific securities. Show assumptions in any numbers.",
        "General information, not financial advice. Check with a CA or a registered "
        "advisor before acting.",
    ),
}
LONG_KINDS = {"legal", "writing", "coding", "reasoning", "research", "medical", "finance"}


@dataclass(frozen=True)
class Choice:
    provider: str
    model: str
    reason: str
    family: str = ""


@dataclass(frozen=True)
class Answer:
    text: str
    provider: str
    model: str
    reason: str
    caveat: str


def _clean_guide(data: object) -> dict[str, list[str]]:
    """Keep only well-formed entries; unknown kinds and providers are ignored."""
    kinds = data.get("kinds") if isinstance(data, dict) else None
    if not isinstance(kinds, dict):
        return {}
    guide: dict[str, list[str]] = {}
    for kind, entries in kinds.items():
        if kind in KINDS and isinstance(entries, list):
            good = [
                e for e in entries
                if isinstance(e, str) and e.split(":")[0] in ("claude", "openai", "gemini")
                and ":" in e and len(e) < 60
            ]  # fmt: skip
            if good:
                guide[kind] = good
    return guide


def _transient(exc: ShilexError) -> bool:
    """Busy or slow: try another model of the same provider (not 'provider is down')."""
    return str(exc).startswith("http 5") or str(exc).endswith("Timeout")


class AIRouter:
    def __init__(
        self,
        ais: dict[str, OtherAI],
        connected: Callable[[str], bool],
        cache_file: Path | None = None,
        http: httpx.AsyncClient | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._ais = ais
        self._connected = connected
        self._cache_file = cache_file
        self._http = http or httpx.AsyncClient(timeout=10, follow_redirects=True)
        self._clock = clock
        self._models: dict[str, tuple[float, list[str]]] = {}
        self._no_quota: dict[str, float] = {}  # "gemini:pro" -> until (learned per account)
        self._busy: dict[str, float] = {}  # "gemini/gemini-flash-latest" -> skip until
        self._guide = dict(DEFAULT_GUIDE) | self._load_cached_guide()
        self._guide_at = -float(GUIDE_TTL_S)

    # -- the guide -------------------------------------------------------------------

    def _load_cached_guide(self) -> dict[str, list[str]]:
        try:
            return (
                _clean_guide(json.loads(self._cache_file.read_text())) if self._cache_file else {}
            )
        except (OSError, ValueError):
            return {}

    async def refresh_guide(self) -> None:
        """Fetch the publisher's model guide (daily); keep the last good one on failure."""
        if self._clock() - self._guide_at < GUIDE_TTL_S:
            return
        self._guide_at = self._clock()
        try:
            resp = await self._http.get(MODEL_GUIDE_URL)
            data = resp.json() if resp.status_code == 200 else None
        except (httpx.HTTPError, ValueError):
            return
        fresh = _clean_guide(data)
        if fresh:
            self._guide = dict(DEFAULT_GUIDE) | fresh
            if self._cache_file is not None:
                try:
                    self._cache_file.write_text(json.dumps(data))
                except OSError:
                    log.debug("model guide not cached", exc_info=True)

    # -- choosing ----------------------------------------------------------------------

    async def _available(self, provider: str) -> list[str]:
        cached = self._models.get(provider)
        if cached and self._clock() - cached[0] < MODELS_TTL_S:
            return cached[1]
        try:
            ids = await self._ais[provider].list_models()
        except ShilexError as exc:
            log.info("%s models unavailable: %s", provider, exc.user_message)
            ids = []
        self._models[provider] = (self._clock(), ids)
        return ids

    async def candidates(self, kind: str, prefer: str = "auto") -> list[Choice]:
        """Connected provider/models for this kind of job, best first."""
        kind = kind if kind in KINDS else "general"
        entries = list(self._guide.get(kind) or DEFAULT_GUIDE["general"])
        # Last resorts that work on free Gemini keys, even when Flash is overloaded.
        entries += [e for e in ("gemini:flash", "gemini:lite") if e not in entries]
        if prefer in self._ais:  # the user named one: try it first
            entries = [e for e in entries if e.startswith(prefer + ":")] + [
                e for e in entries if not e.startswith(prefer + ":")
            ] or [f"{prefer}:"]
        found: list[Choice] = []
        for rank, entry in enumerate(entries):
            provider, family = entry.split(":", 1)
            if provider not in self._ais or not self._connected(provider):
                continue
            if self._no_quota.get(entry, 0.0) > self._clock():
                continue  # this account's plan doesn't include that family
            ids = await self._available(provider)
            small = [s for s in ("mini", "nano", "lite") if s not in family]
            wanted = [
                i for i in ids if family in i and not any(has_word(i, s) for s in small)
            ]  # fmt: skip
            if not wanted or any(c.model == wanted[0] for c in found):
                continue
            why = f"best connected choice for {kind}" if rank == 0 else f"good for {kind}"
            if prefer == provider:
                why = "you asked for " + self._ais[provider].label
            found.append(Choice(provider, wanted[0], why, entry))
        return found

    async def run(
        self, task: str, kind: str, web: bool, prefer: str = "auto",
        images: tuple[bytes, ...] = (), system: str = "",
    ) -> Answer:  # fmt: skip
        await self.refresh_guide()
        kind = kind if kind in KINDS else "general"
        choices = await self.candidates(kind, prefer)
        if not choices:
            raise ShilexError("no model", user_message="No connected AI can do this right now.")
        rule, caveat = CARE.get(kind, ("", ""))
        system = system or SYSTEM + (" " + rule if rule else "")
        tokens = 4000 if kind in LONG_KINDS else 1500
        last: ShilexError | None = None
        failed: set[str] = set()
        now = self._clock()
        ready = [c for c in choices if self._busy.get(f"{c.provider}/{c.model}", 0.0) <= now]
        for choice in ready or choices:  # fall back down the list when one fails
            if choice.provider in failed:
                continue
            try:
                async with asyncio.timeout(STEP_TIMEOUT_S.get(kind)):
                    text = await self._ask(choice, task, web, system, tokens, images)
            except TimeoutError:
                log.info("%s/%s too slow for %s; trying the next", choice.provider, choice.model,
                         kind)  # fmt: skip
                last = ShilexError("Timeout", user_message="The AI took too long to answer.")
                self._busy[f"{choice.provider}/{choice.model}"] = self._clock() + BUSY_S
                continue
            except ShilexError as exc:
                log.info("%s/%s failed: %s; trying the next", choice.provider, choice.model, exc)
                last = exc
                if str(exc) == "quota" and choice.provider == "gemini":
                    # Free Gemini keys lack whole families (e.g. Pro): remember, use the next.
                    self._no_quota[choice.family] = self._clock() + NO_QUOTA_S
                elif _transient(exc):
                    self._busy[f"{choice.provider}/{choice.model}"] = self._clock() + BUSY_S
                else:
                    failed.add(choice.provider)  # no credit / bad key / offline: all its models
                continue
            return Answer(text, choice.provider, choice.model, choice.reason, caveat)
        assert last is not None
        raise last

    async def _ask(
        self, choice: Choice, task: str, web: bool, system: str, tokens: int,
        images: tuple[bytes, ...] = (),
    ) -> str:  # fmt: skip
        ai = self._ais[choice.provider]
        try:
            return await ai.ask(task, choice.model, web, system, tokens, images)
        except ShilexError as exc:
            if not str(exc).startswith("http 5"):
                raise
            await asyncio.sleep(2)  # briefly overloaded: one more try
            return await ai.ask(task, choice.model, web, system, tokens, images)
