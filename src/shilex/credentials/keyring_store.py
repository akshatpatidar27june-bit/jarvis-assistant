"""CredentialStore backed by macOS Keychain / Windows Credential Manager via ``keyring``."""

from __future__ import annotations

import logging

import keyring
from keyring.errors import KeyringError, PasswordDeleteError

from shilex.branding import KEYRING_SERVICE
from shilex.credentials.redaction import SECRETS, SecretRegistry
from shilex.credentials.store import CredentialKey, CredentialStoreError

log = logging.getLogger(__name__)

_FRIENDLY = {
    "keyring.backends.macOS": "macOS Keychain",
    "keyring.backends.Windows": "Windows Credential Manager",
    "keyring.backends.SecretService": "Secret Service",
}


class KeyringCredentialStore:
    def __init__(self, service: str = KEYRING_SERVICE, registry: SecretRegistry = SECRETS) -> None:
        self._service = service
        self._registry = registry
        self.access_refused = False  # macOS refused a read (user clicked Deny)
        backend = keyring.get_keyring()
        module = type(backend).__module__
        self.backend_name = _FRIENDLY.get(module, type(backend).__name__)

    def get(self, key: CredentialKey) -> str | None:
        try:
            value = keyring.get_password(self._service, key.value)
        except KeyringError as exc:
            raise CredentialStoreError(f"vault read failed: {type(exc).__name__}") from exc
        self._registry.register(value)
        return value

    def set(self, key: CredentialKey, value: str) -> None:
        if not value:
            raise ValueError("refusing to store an empty secret")
        self._registry.register(value)
        try:
            keyring.set_password(self._service, key.value, value)
        except KeyringError as exc:
            raise CredentialStoreError(f"vault write failed: {type(exc).__name__}") from exc

    def delete(self, key: CredentialKey) -> None:
        try:
            keyring.delete_password(self._service, key.value)
        except PasswordDeleteError:
            pass
        except KeyringError as exc:
            raise CredentialStoreError(f"vault delete failed: {type(exc).__name__}") from exc

    def exists(self, key: CredentialKey) -> bool:
        """False when access is refused too (e.g. the user clicked Deny on the macOS
        keychain prompt), so status checks never stop the app from starting."""
        try:
            return self.get(key) is not None
        except CredentialStoreError:
            log.warning("keychain item %s couldn't be read (access refused?)", key.value)
            self.access_refused = True
            return False
