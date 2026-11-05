"""Several Google accounts, and which one each Google service uses.

Up to five accounts can be signed in (one keychain item each). Gmail,
Calendar, Contacts and YouTube each follow the account chosen in settings
(by email); unset or unknown means the first connected account. Clients get
a ``ServiceAuth``, so they always talk to the right account without knowing
there are several.
"""

from __future__ import annotations

import logging
from collections.abc import Callable

import httpx

from shilex.core.errors import NotConnectedError, ShilexError
from shilex.credentials.store import CredentialKey, CredentialStore
from shilex.integrations.google.auth import (
    GoogleAuth,
    GoogleAuthError,
    OAuthClient,
    SignInRunner,
    browser_sign_in,
)

log = logging.getLogger(__name__)

SLOTS = (
    CredentialKey.GOOGLE_OAUTH_REFRESH,
    CredentialKey.GOOGLE_OAUTH_REFRESH_2,
    CredentialKey.GOOGLE_OAUTH_REFRESH_3,
    CredentialKey.GOOGLE_OAUTH_REFRESH_4,
    CredentialKey.GOOGLE_OAUTH_REFRESH_5,
)
SERVICES = ("gmail", "calendar", "contacts", "youtube")


class GoogleAccounts:
    def __init__(
        self,
        vault: CredentialStore,
        choice: Callable[[str], str] = lambda _service: "",
        sign_in: SignInRunner = browser_sign_in,
        http: httpx.AsyncClient | None = None,
        enabled: bool = True,
    ) -> None:
        self._enabled = enabled  # off: every account looks signed out (tokens are kept)
        self._choice = choice  # service -> chosen email ("" = first account)
        self._vault = vault
        self._slots = [GoogleAuth(vault, sign_in, http, token_key=key) for key in SLOTS]
        self.first_slot = self._slots[0]  # also holds the shared OAuth client

    # -- the OAuth app (shared by all accounts) ------------------------------------

    def has_client(self) -> bool:
        return self.first_slot.has_client()

    def set_client(self, client: OAuthClient) -> None:
        self.first_slot.set_client(client)

    # -- accounts -----------------------------------------------------------------

    def accounts(self) -> list[GoogleAuth]:
        return [a for a in self._slots if self._enabled and a.is_connected()]

    def any_connected(self) -> bool:
        return bool(self.accounts())

    def emails(self) -> list[str]:
        return [a.email or "Google account" for a in self.accounts()]

    async def load_emails(self) -> None:
        for account in self.accounts():
            await account.refresh_email()

    async def add(self) -> str:
        """Sign in an account (Google shows its account chooser). Choosing an account
        that's already connected refreshes it instead (e.g. to grant new permissions)."""
        if not self._enabled:
            raise GoogleAuthError("off", user_message="Google sign-in is turned off for now.")
        free = next((a for a in self._slots if not a.is_connected()), None)
        if free is None:
            raise GoogleAuthError("full", user_message="Up to 5 Google accounts can be added.")
        client = self.first_slot.client()
        if client is not None and not free.has_client():
            free.set_client(client)
        email = await free.sign_in()
        existing = next((a for a in self.accounts() if a is not free and a.email == email), None)
        if existing is not None:
            # Same account again: move the fresh token into its slot (no revoke).
            token = self._vault.get(free.token_key)
            if token:
                self._vault.set(existing.token_key, token)
            self._vault.delete(free.token_key)
            free.reload()
            free.email = None
            existing.reload()
        return email

    def cancel_sign_in(self) -> None:
        for account in self._slots:
            account.cancel_sign_in()

    async def remove(self, email: str) -> None:
        for account in self.accounts():
            if account.email == email:
                await account.sign_out()

    def for_service(self, service: str) -> GoogleAuth | None:
        connected = self.accounts()
        wanted = self._choice(service)
        chosen = next((a for a in connected if wanted and a.email == wanted), None)
        return chosen or (connected[0] if connected else None)


class ServiceAuth:
    """Looks like one Google account to a client; follows the user's choice."""

    def __init__(self, accounts: GoogleAccounts, service: str) -> None:
        self._accounts = accounts
        self.service = service

    def _current(self) -> GoogleAuth | None:
        return self._accounts.for_service(self.service)

    def _require(self) -> GoogleAuth:
        account = self._current()
        if account is None:
            raise NotConnectedError(
                "google not connected", user_message="Connect your Google account first."
            )
        return account

    @property
    def email(self) -> str | None:
        account = self._current()
        return account.email if account else None

    def is_connected(self) -> bool:
        return self._current() is not None

    def granted_scopes(self) -> frozenset[str]:
        account = self._current()
        return account.granted_scopes() if account else frozenset()

    async def access_token(self) -> str:
        return await self._require().access_token()

    def access_token_sync(self) -> str:
        return self._require().access_token_sync()


def describe_error(exc: Exception) -> str:
    return exc.user_message if isinstance(exc, ShilexError) else "Google sign-in failed."
