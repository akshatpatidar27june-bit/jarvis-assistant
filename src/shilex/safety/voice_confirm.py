"""Approve or reject a pending confirmation by voice — with local evidence.

A spoken answer only counts when all of these hold:
* exactly one pending request allows voice (no guessing which one);
* the local VAD detected the user starting to speak *after* the request was
  raised (plus a grace period), so earlier speech or model audio can't count;
* the final transcript of that utterance is a short, unambiguous yes or no
  in English, Hindi or Hinglish.
Anything else is ignored and the on-screen drawer stays open.
"""

from __future__ import annotations

import logging
import unicodedata
from collections.abc import Callable
from enum import StrEnum
from typing import Any

from shilex.ai.events import TranscriptUpdated
from shilex.core.events import Event, EventBus
from shilex.safety.confirmation import ConfirmationRequested, ConfirmationResolved, Resolver
from shilex.safety.risk import OriginKind, RiskLevel
from shilex.safety.standing import add_rule, offerable

log = logging.getLogger(__name__)

GRACE_S = 0.3
MAX_WORDS = 6

_YES = {
    "yes", "yeah", "yep", "yup", "ok", "okay", "sure", "confirm", "confirmed", "send",
    "haan", "haa", "han", "ji", "hanji", "haanji", "theek", "thik", "bhej", "bhejo",
    "bhejdo", "karo", "kardo", "chalo", "approve", "proceed", "हाँ", "हां", "जी", "ठीक",
    "भेज", "भेजो", "करो",
    # English words as the recogniser often writes them in Devanagari.
    "यस", "येस", "ओके", "ओकै", "कंफर्म", "कन्फर्म", "कंफर्मड", "सेंड", "श्योर", "डन",
}  # fmt: skip
_YES_PHRASES = ("go ahead", "do it", "send it", "kar do", "bhej do", "theek hai", "thik hai")
_NO = {
    "no", "nope", "nah", "cancel", "stop", "dont", "don't", "nahi", "nahin", "nai", "mat",
    "ruk", "ruko", "rukk", "reject", "abort", "नहीं", "नही", "मत", "रुको", "रुक", "कैंसल",
    "नो", "कैंसिल", "स्टॉप",
}  # fmt: skip
# Explicit negative phrases win even though they contain a "yes" verb ("mat bhejo").
_NO_PHRASES = (
    "rehne do", "rahne do", "mat bhejo", "mat karo", "ruk jao", "don't send", "do not send",
    "रहने दो", "मत भेजो", "मत करो",
)  # fmt: skip
# Verbs that only mean "do it"; they say yes on their own but not next to a no word.
_BARE_VERBS = {"karo", "kardo", "करो", "kar", "do"}
# Words that signal the user wants something different, not a plain yes/no.
_MODIFIERS = {
    "but", "instead", "change", "edit", "wait", "actually", "lekin", "par", "magar",
    "badal", "badlo", "aur", "also", "लेकिन", "पर", "बदल", "बदलो",
}  # fmt: skip


def _strip_punctuation(text: str) -> str:
    # Keep letters, combining marks (Devanagari matras) and digits.
    return "".join(
        ch if ch.isspace() or ch == "'" or unicodedata.category(ch)[0] in "LMN" else " "
        for ch in text
    )


class Answer(StrEnum):
    YES = "yes"
    NO = "no"
    UNCLEAR = "unclear"


def classify(text: str) -> Answer:
    norm = " ".join(_strip_punctuation(text.lower()).split())
    words = norm.split()
    if not words or len(words) > MAX_WORDS or any(w in _MODIFIERS for w in words):
        return Answer.UNCLEAR
    if any(p in norm for p in _NO_PHRASES):
        return Answer.NO
    no = any(w in _NO for w in words)
    # "कैंसिल करो" / "nahi, cancel karo": a bare "do it" verb next to a clear no is a no.
    yes = any(w in _YES and not (no and w in _BARE_VERBS) for w in words) or any(
        p in norm for p in _YES_PHRASES
    )
    if no and not yes:
        return Answer.NO
    if yes and not no:
        return Answer.YES
    return Answer.UNCLEAR


# Destructive approvals by voice must name the action too ("haan, delete karo").
_ACTION_WORDS = {
    "delete", "remove", "trash", "erase", "discard", "uninstall", "quit", "clear", "reset",
    "hatao", "hata", "hatado", "mitao", "mita", "mitado", "nikalo", "nikaal",
    "डिलीट", "हटाओ", "हटा", "मिटाओ", "मिटा", "रिमूव", "निकालो",
}  # fmt: skip
_ACTION_PHRASES = ("sign out", "log out", "logout", "signout", "साइन आउट", "लॉग आउट")


# "Always allow" spoken as the answer: approve and remember (safety/standing.py).
_ALWAYS = {"always", "hamesha", "hamesa", "humesha", "हमेशा", "ऑलवेज"}
_ALWAYS_PHRASES = ("allow always", "ask nahi", "mat poocho", "mat pucho", "मत पूछो")


def is_always_allow(text: str) -> bool:
    """A short answer that means "yes, and don't ask again for this" (never with a no)."""
    norm = " ".join(_strip_punctuation(text.lower()).split())
    words = norm.split()
    if not words or len(words) > MAX_WORDS or any(w in _MODIFIERS for w in words):
        return False
    if any(w in _NO for w in words) and not any(p in norm for p in _ALWAYS_PHRASES):
        return False
    return any(w in _ALWAYS for w in words) or any(p in norm for p in _ALWAYS_PHRASES)


def classify_destructive(text: str) -> Answer:
    """Like classify, but a yes must also name the action; a plain "yes" stays unclear."""
    answer = classify(text)
    if answer is not Answer.YES:
        return answer  # a "no" always counts
    norm = " ".join(_strip_punctuation(text.lower()).split())
    named = any(w in _ACTION_WORDS for w in norm.split()) or any(p in norm for p in _ACTION_PHRASES)
    return Answer.YES if named else Answer.UNCLEAR


class VoiceConfirmationListener:
    """Applies a spoken yes/no to the request the user is looking at.

    The UI always shows the oldest pending request (drawer or floating popup),
    so a spoken answer applies to that one only — and only if it allows voice,
    and the user started speaking *after* it came to the front. When it's
    resolved, the next request comes to the front with a fresh clock, so one
    "yes" can never approve two requests.
    """

    def __init__(
        self,
        bus: EventBus,
        resolver: Resolver,
        *,
        now: Callable[[], float],
        spoke_after: Callable[[float], bool],
        enabled: Callable[[], bool] = lambda: True,
        accepts: Callable[[str], bool] = lambda _text: True,
        rules: Any = None,  # the SettingsStore that keeps "Always allow" rules
    ) -> None:
        if resolver.kind is not OriginKind.VOICE:
            raise ValueError("VoiceConfirmationListener needs the VOICE resolver")
        self._resolver = resolver
        self._now = now
        self._spoke_after = spoke_after
        self._enabled = enabled
        self._accepts = accepts
        self._rules = rules
        # request id -> (voice allowed, needs the stronger check), oldest first
        self._pending: dict[str, tuple[bool, bool]] = {}
        self._always: dict[str, tuple[str, str, RiskLevel]] = {}  # id -> tool, app, risk
        self._front_since = 0.0  # when the current front request became visible
        bus.subscribe(
            self._on_event,
            types={
                ConfirmationRequested.event_type,
                ConfirmationResolved.event_type,
                TranscriptUpdated.event_type,
            },
        )

    def _front(self) -> str | None:
        return next(iter(self._pending), None)

    def _on_event(self, event: Event) -> None:
        payload = event.payload
        if isinstance(payload, ConfirmationRequested):
            if not self._pending:
                self._front_since = self._now()
            request = payload.request
            self._pending[request.id] = (
                OriginKind.VOICE in request.allowed_origins,
                request.risk >= RiskLevel.DESTRUCTIVE,
            )
            if request.allow_scope:
                self._always[request.id] = (request.tool_id, request.allow_scope, request.risk)
        elif isinstance(payload, ConfirmationResolved):
            was_front = payload.request.id == self._front()
            self._pending.pop(payload.request.id, None)
            self._always.pop(payload.request.id, None)
            if was_front:
                self._front_since = self._now()
        elif isinstance(payload, TranscriptUpdated) and payload.role == "user" and payload.final:
            self._consider(payload.text)

    def _consider(self, text: str) -> None:
        front = self._front()
        if not self._enabled() or front is None:
            return
        voice_ok, strong = self._pending[front]
        if not voice_ok:
            log.info("front request needs a click; ignoring spoken answer")
            return
        if not self._spoke_after(self._front_since + GRACE_S):
            log.info("ignoring answer without fresh local speech")
            return
        if not self._accepts(text):
            log.info("media playing; spoken answers must start with the assistant's name")
            return
        always = self._always.get(front)
        if always is not None and self._rules is not None and is_always_allow(text):
            tool_id, app, risk = always
            if offerable(tool_id, risk, app):
                add_rule(self._rules, tool_id, app)
                result = self._resolver.approve(
                    front, {"answer": "always", "words": len(text.split())}
                )
                log.info("voice always-allow (%s in %s) -> %s", tool_id, app,
                         "ok" if result.ok else result.reason)  # fmt: skip
                return
        answer = classify_destructive(text) if strong else classify(text)
        if answer is Answer.UNCLEAR:
            if strong:
                log.info("destructive action: a spoken yes must name the action")
            return
        evidence = {"answer": answer.value, "words": len(text.split())}
        if answer is Answer.YES:
            result = self._resolver.approve(front, evidence)
        else:
            result = self._resolver.reject(front, evidence)
        log.info("voice %s -> %s", answer.value, "ok" if result.ok else result.reason)
