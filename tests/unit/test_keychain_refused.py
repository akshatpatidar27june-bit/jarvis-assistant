"""A refused keychain read (user clicked Deny) must never stop the app from starting."""

from __future__ import annotations

from shilex.credentials.store import CredentialKey, CredentialStoreError, MemoryCredentialStore
from shilex.integrations.google.auth import GoogleAuth
from shilex.integrations.mail.tools import load_account


class RefusingStore(MemoryCredentialStore):
    def __init__(self) -> None:
        super().__init__()
        self.access_refused = False

    def get(self, key: CredentialKey) -> str | None:
        raise CredentialStoreError("vault read failed: KeyringError")

    def exists(self, key: CredentialKey) -> bool:
        self.access_refused = True
        return False


def test_mail_account_reads_as_not_connected():
    store = RefusingStore()
    assert load_account(store) is None
    assert store.access_refused


def test_google_status_reads_as_not_connected():
    auth = GoogleAuth(RefusingStore())
    assert auth.granted_scopes() == frozenset()
    assert not auth.is_connected()
