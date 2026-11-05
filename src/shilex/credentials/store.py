"""Secret storage contract.

Implementations persist secrets in the OS credential vault. Every value read
or written is registered with the redaction registry so it can never appear in
logs or diagnostic reports.
"""

from __future__ import annotations

import threading
from enum import StrEnum
from typing import Protocol

from shilex.credentials.redaction import SECRETS, SecretRegistry


class CredentialKey(StrEnum):
    GEMINI_API_KEY = "ai.gemini.api_key"
    BRAVE_API_KEY = "search.brave.api_key"
    ANTHROPIC_API_KEY = "ai.anthropic.api_key"  # optional: Claude for research
    OPENAI_API_KEY = "ai.openai.api_key"  # optional: OpenAI for research
    MAIL_ACCOUNT = "mail.imap.account"  # JSON: address, password, servers
    # Extra other-email accounts (one keychain item each).
    MAIL_ACCOUNT_2 = "mail.imap.account.2"
    MAIL_ACCOUNT_3 = "mail.imap.account.3"
    MAIL_ACCOUNT_4 = "mail.imap.account.4"
    MAIL_ACCOUNT_5 = "mail.imap.account.5"
    GOOGLE_OAUTH_CLIENT = "oauth.google.client"
    GOOGLE_OAUTH_REFRESH = "oauth.google.refresh_token"
    # Extra Google accounts (one keychain item each).
    GOOGLE_OAUTH_REFRESH_2 = "oauth.google.refresh_token.2"
    GOOGLE_OAUTH_REFRESH_3 = "oauth.google.refresh_token.3"
    GOOGLE_OAUTH_REFRESH_4 = "oauth.google.refresh_token.4"
    GOOGLE_OAUTH_REFRESH_5 = "oauth.google.refresh_token.5"
    DEVICE_PRIVATE_KEY = "device.private_key"
    ACCOUNT_REFRESH = "account.refresh_token"
    HEALTH_PROBE = "diagnostics.probe"


class CredentialStoreError(Exception):
    """The vault is unavailable or refused the operation."""


class CredentialStore(Protocol):
    backend_name: str

    def get(self, key: CredentialKey) -> str | None: ...
    def set(self, key: CredentialKey, value: str) -> None: ...
    def delete(self, key: CredentialKey) -> None: ...

    def exists(self, key: CredentialKey) -> bool: ...


class MemoryCredentialStore:
    """Non-persistent store for tests and headless dev runs."""

    backend_name = "memory"

    def __init__(self, registry: SecretRegistry = SECRETS) -> None:
        self._values: dict[CredentialKey, str] = {}
        self._lock = threading.Lock()
        self._registry = registry

    def get(self, key: CredentialKey) -> str | None:
        with self._lock:
            value = self._values.get(key)
        self._registry.register(value)
        return value

    def set(self, key: CredentialKey, value: str) -> None:
        self._registry.register(value)
        with self._lock:
            self._values[key] = value

    def delete(self, key: CredentialKey) -> None:
        with self._lock:
            self._values.pop(key, None)

    def exists(self, key: CredentialKey) -> bool:
        with self._lock:
            return key in self._values
