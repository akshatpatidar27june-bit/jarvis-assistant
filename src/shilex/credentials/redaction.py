"""Scrub secrets and personal identifiers from text before it leaves the process.

Used by the log filter and the diagnostics report. Two layers:

* pattern-based: API-key / token shapes, emails, phone numbers;
* value-based: any secret value the CredentialStore has handed out this run is
  registered here and replaced verbatim wherever it appears.
"""

from __future__ import annotations

import re
import threading

_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"AIza[0-9A-Za-z_\-]{30,}"), "[REDACTED_API_KEY]"),
    (re.compile(r"(?i)bearer\s+[A-Za-z0-9._\-~+/]+=*"), "Bearer [REDACTED]"),
    (re.compile(r"ya29\.[0-9A-Za-z_\-]+"), "[REDACTED_OAUTH_TOKEN]"),
    (re.compile(r"1//[0-9A-Za-z_\-]{20,}"), "[REDACTED_REFRESH_TOKEN]"),
    (re.compile(r"GOCSPX-[0-9A-Za-z_\-]{10,}"), "[REDACTED_CLIENT_SECRET]"),
    (re.compile(r"\b(code|state|access_token|id_token)=[^&\s\"']+"), r"\1=[REDACTED]"),
    (re.compile(r"\b4/0[0-9A-Za-z_\-]{20,}"), "[REDACTED_AUTH_CODE]"),
    (
        re.compile(r"(?i)\b(api[_-]?key|token|secret|password)\b(\s*[=:]\s*)([^\s,;\"']+)"),
        r"\1\2[REDACTED]",
    ),
    (re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}"), "[EMAIL]"),
    # Phone numbers, but not ISO dates like 2027-10-10 (they made audit logs unreadable).
    (re.compile(r"(?<!\w)(?!\d{4}-\d{2}-\d{2}(?!\d))\+?\d[\d\s\-]{8,}\d(?!\w)"), "[PHONE]"),
)

_MIN_SECRET_LEN = 6


class SecretRegistry:
    """Process-wide set of live secret values that must never be emitted."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._values: set[str] = set()

    def register(self, value: str | None) -> None:
        if value and len(value) >= _MIN_SECRET_LEN:
            with self._lock:
                self._values.add(value)

    def snapshot(self) -> tuple[str, ...]:
        with self._lock:
            # Longest first so a secret containing another is fully replaced.
            return tuple(sorted(self._values, key=len, reverse=True))


SECRETS = SecretRegistry()


def redact(text: str, registry: SecretRegistry = SECRETS) -> str:
    for value in registry.snapshot():
        text = text.replace(value, "[REDACTED_SECRET]")
    for pattern, replacement in _PATTERNS:
        text = pattern.sub(replacement, text)
    return text
