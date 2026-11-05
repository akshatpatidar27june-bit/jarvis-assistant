"""Up to five other-email (IMAP/SMTP) accounts, one keychain item each.

The first slot is the original single account, so existing setups keep working.
Adding an address that is already connected replaces it in its slot.
"""

from __future__ import annotations

from collections.abc import Callable

from shilex.credentials.redaction import SECRETS
from shilex.credentials.store import CredentialKey, CredentialStore, CredentialStoreError
from shilex.integrations.mail.client import (
    ImapFactory,
    MailAccount,
    MailClient,
    SmtpFactory,
    _imap,
    _smtp,
)

SLOTS: tuple[CredentialKey, ...] = (
    CredentialKey.MAIL_ACCOUNT,
    CredentialKey.MAIL_ACCOUNT_2,
    CredentialKey.MAIL_ACCOUNT_3,
    CredentialKey.MAIL_ACCOUNT_4,
    CredentialKey.MAIL_ACCOUNT_5,
)


def load_account(
    credentials: CredentialStore, key: CredentialKey = CredentialKey.MAIL_ACCOUNT
) -> MailAccount | None:
    # exists() first: a refused keychain read (user clicked Deny) means "not connected"
    # here instead of stopping the app from starting.
    if not credentials.exists(key):
        return None
    try:
        raw = credentials.get(key)
    except CredentialStoreError:
        return None
    if not raw:
        return None
    account = MailAccount.from_json(raw)
    SECRETS.register(account.password)  # never shows up in logs or reports
    return account


class MailAccounts:
    def __init__(
        self,
        credentials: CredentialStore,
        imap_factory: ImapFactory = _imap,
        smtp_factory: SmtpFactory = _smtp,
    ) -> None:
        self._credentials = credentials
        self._cache: dict[CredentialKey, MailAccount | None] = {}
        self._clients = {
            key: MailClient(self._loader(key), imap_factory, smtp_factory) for key in SLOTS
        }

    def _loader(self, key: CredentialKey) -> Callable[[], MailAccount | None]:
        def load() -> MailAccount | None:  # keychain read once; refreshed on save/remove
            if key not in self._cache:
                self._cache[key] = load_account(self._credentials, key)
            return self._cache[key]

        return load

    def connected(self) -> list[MailClient]:
        return [c for c in self._clients.values() if c.address]

    def addresses(self) -> list[str]:
        return [c.address for c in self.connected()]

    @property
    def first(self) -> MailClient:
        """The first connected account (or the empty first slot)."""
        connected = self.connected()
        return connected[0] if connected else self._clients[SLOTS[0]]

    def find(self, address: str) -> MailClient | None:
        wanted = address.strip().lower()
        return next((c for c in self.connected() if c.address.lower() == wanted), None)

    def verifier(self) -> MailClient:
        return self._clients[SLOTS[0]]  # any client can verify a not-yet-saved account

    def save(self, account: MailAccount) -> bool:
        """Store in the slot already holding this address, else the first free one."""
        key = next(
            (k for k, c in self._clients.items() if c.address.lower() == account.email.lower()),
            None,
        ) or next((k for k, c in self._clients.items() if not c.address), None)
        if key is None:
            return False
        self._credentials.set(key, account.to_json())
        self._cache[key] = account
        return True

    def remove(self, address: str) -> None:
        wanted = address.strip().lower()
        for key, client in self._clients.items():
            if client.address.lower() == wanted:
                self._credentials.delete(key)
                self._cache[key] = None

    def remove_all(self) -> None:
        for key, client in self._clients.items():
            if client.address:
                self._credentials.delete(key)
                self._cache[key] = None
