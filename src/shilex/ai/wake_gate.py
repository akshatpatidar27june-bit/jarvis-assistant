"""Wake-word gate: while music or a video is playing, only speech addressed to
the assistant ("Jarvis, …") gets an answer or runs tools.

The realtime model hears everything (lyrics included) and may start replying to
it. The gate holds that reply until the user's transcript shows the wake word;
if it never does, the reply is dropped and any tool call is refused. A short
follow-up window after an addressed reply lets the conversation continue
without repeating the name, but only for speech that looks like the user's
(music often transcribes as Korean or Japanese gibberish; that never counts).
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Callable

from shilex.branding import WAKE_WORD_PATTERN

FOLLOW_UP_S = 8.0
MAX_FOREIGN_SHARE = 0.3  # letters outside Latin/Devanagari/Gujarati
TOOL_WAIT_S = 1.2  # the transcript can trail the model's tool call slightly
MAX_HELD_BYTES = 24_000 * 2 * 8  # ~8 s of 24 kHz 16-bit audio

_WAKE = re.compile(WAKE_WORD_PATTERN, re.IGNORECASE)


def mentions_wake_word(text: str) -> bool:
    return bool(_WAKE.search(text))


def _own_script(ch: str) -> bool:
    code = ord(ch)
    return code < 0x250 or 0x900 <= code <= 0x97F or 0xA80 <= code <= 0xAFF


def sounds_like_user(text: str) -> bool:
    """Speech in the user's scripts (English, Hindi, Gujarati), not lyrics that the
    recogniser turned into another language."""
    letters = [ch for ch in text if ch.isalpha()]
    if not letters:
        return False
    foreign = sum(1 for ch in letters if not _own_script(ch))
    return foreign / len(letters) <= MAX_FOREIGN_SHARE


class WakeGate:
    def __init__(self, active: Callable[[], bool], now: Callable[[], float]) -> None:
        self._active = active
        self._now = now
        self._addressed = False
        self._heard = ""  # user transcript of the current turn
        self._follow_until = 0.0
        self._audio: list[tuple[bytes, int]] = []
        self._held_bytes = 0
        self._text: list[str] = []
        self._addressed_event: asyncio.Event | None = None

    @property
    def active(self) -> bool:
        return self._active()

    def allows(self) -> bool:
        if not self._active() or self._addressed:
            return True
        return self._now() < self._follow_until and sounds_like_user(self._heard)

    def hear(self, text: str) -> bool:
        """User transcript text; True if it just made the turn count."""
        before = self.allows()
        self._heard += text
        if mentions_wake_word(self._heard):  # the name can arrive split across chunks
            self._addressed = True
        if before or not self.allows():
            return False
        if self._addressed_event is not None:
            self._addressed_event.set()
        return True

    def open_turn(self) -> None:
        """Typed text and app notices are always meant for the assistant."""
        self._addressed = True
        if self._addressed_event is not None:
            self._addressed_event.set()

    def accepts_answer(self, text: str) -> bool:
        """Spoken approvals during playback must name the assistant explicitly."""
        return not self._active() or mentions_wake_word(text)

    def hold_audio(self, pcm: bytes, rate: int) -> None:
        if self._held_bytes + len(pcm) <= MAX_HELD_BYTES:
            self._audio.append((pcm, rate))
            self._held_bytes += len(pcm)

    def hold_text(self, text: str) -> None:
        self._text.append(text)

    def release(self) -> tuple[list[tuple[bytes, int]], list[str]]:
        audio, text = self._audio, self._text
        self._audio, self._text, self._held_bytes = [], [], 0
        return audio, text

    async def wait_addressed(self, timeout: float = TOOL_WAIT_S) -> bool:  # noqa: ASYNC109
        if self.allows():
            return True
        self._addressed_event = event = asyncio.Event()
        try:
            async with asyncio.timeout(timeout):
                await event.wait()
        except TimeoutError:
            return False
        finally:
            self._addressed_event = None
        return True

    def end_turn(self) -> bool:
        """Turn finished. True if its reply was dropped (not addressed)."""
        dropped = not self.allows()
        if self._addressed:
            self._follow_until = self._now() + FOLLOW_UP_S
        self._addressed = False
        self._heard = ""
        self.release()
        return dropped
