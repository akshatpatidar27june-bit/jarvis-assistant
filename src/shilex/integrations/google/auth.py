"""Google account connection via OAuth (installed-app flow, PKCE, loopback).

The user signs in on Google's own page in their browser; this app never sees
a password. Only the resulting authorized-user token (with refresh token) is
kept, in the OS credential vault.

The OAuth *client* (ID + secret of a "Desktop app" client) identifies the app
to Google. Release builds carry the publisher's client as a bundled file
(``shilex/resources/google_client.json``, never in git), so users just sign in.
Google documents that a desktop client's secret is not confidential: it can't
read anyone's data without that user's own sign-in. A user may still set their
own client (kept in the vault); it wins, because tokens are tied to the client
that issued them.
"""

from __future__ import annotations

import asyncio
import json
import logging
import threading
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any, Protocol

import httpx

from shilex.branding import GOOGLE_PUBLISHER_SIGN_IN
from shilex.core.errors import NotConnectedError, ShilexError
from shilex.credentials.store import CredentialKey, CredentialStore, CredentialStoreError

log = logging.getLogger(__name__)

# Reading Gmail is a Google "restricted" permission (a paid yearly security audit before
# the publisher's app may offer it to everyone), so the app's own sign-in asks only to
# *send* Gmail. People who set up their own Google project (Settings → Google → own
# client) sign in with full Gmail access for themselves.
SCOPE_GMAIL = "https://www.googleapis.com/auth/gmail.modify"  # legacy grants
SCOPE_GMAIL_READ = "https://www.googleapis.com/auth/gmail.readonly"
SCOPE_GMAIL_COMPOSE = "https://www.googleapis.com/auth/gmail.compose"
SCOPE_GMAIL_SEND = "https://www.googleapis.com/auth/gmail.send"
SCOPE_CALENDAR = "https://www.googleapis.com/auth/calendar.events"
SCOPE_CONTACTS = "https://www.googleapis.com/auth/contacts.readonly"
SCOPE_YOUTUBE = "https://www.googleapis.com/auth/youtube.readonly"
SCOPES: tuple[str, ...] = (  # the app's own sign-in: all verifiable without an audit
    "openid",
    "https://www.googleapis.com/auth/userinfo.email",
    SCOPE_GMAIL_SEND,
    SCOPE_CALENDAR,
    SCOPE_CONTACTS,
    SCOPE_YOUTUBE,
)  # fmt: skip
FULL_SCOPES: tuple[str, ...] = (
    *(scope for scope in SCOPES if scope != SCOPE_GMAIL_SEND),
    SCOPE_GMAIL_READ,
    SCOPE_GMAIL_COMPOSE,
)


def effective_scopes(granted: frozenset[str]) -> frozenset[str]:
    """Full Gmail access includes sending."""
    if SCOPE_GMAIL in granted:
        return granted | {SCOPE_GMAIL_READ, SCOPE_GMAIL_COMPOSE, SCOPE_GMAIL_SEND}
    return granted | {SCOPE_GMAIL_SEND} if SCOPE_GMAIL_COMPOSE in granted else granted


SIGN_IN_TIMEOUT_S = 600  # first sign-in has extra "unverified app" screens
_USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
_REVOKE_URL = "https://oauth2.googleapis.com/revoke"
_AUTH_URI = "https://accounts.google.com/o/oauth2/auth"
_TOKEN_URI = "https://oauth2.googleapis.com/token"  # noqa: S105 - public endpoint


class GoogleAuthError(ShilexError):
    code = "google_auth"


@dataclass(frozen=True)
class OAuthClient:
    client_id: str
    client_secret: str

    @classmethod
    def parse(cls, text: str) -> OAuthClient:
        """Accept {"client_id","client_secret"} or Google's downloaded client JSON."""
        try:
            data = json.loads(text)
        except ValueError as exc:
            raise GoogleAuthError("bad client json", user_message="That isn't valid JSON.") from exc
        if isinstance(data, dict):
            if "web" in data and "installed" not in data:
                raise GoogleAuthError(
                    "web client", user_message="Choose OAuth credentials of type Desktop app."
                )
            data = data.get("installed") or data
        client_id = str(data.get("client_id", "")).strip() if isinstance(data, dict) else ""
        secret = str(data.get("client_secret", "")).strip() if isinstance(data, dict) else ""
        if not client_id.endswith(".apps.googleusercontent.com") or not secret:
            raise GoogleAuthError(
                "incomplete client",
                user_message="Enter the Client ID (…apps.googleusercontent.com) and Client secret.",
            )
        return cls(client_id, secret)

    def to_json(self) -> str:
        return json.dumps({"client_id": self.client_id, "client_secret": self.client_secret})

    def flow_config(self) -> dict[str, Any]:
        return {
            "installed": {
                "client_id": self.client_id,
                "client_secret": self.client_secret,
                "auth_uri": _AUTH_URI,
                "token_uri": _TOKEN_URI,
                "redirect_uris": ["http://127.0.0.1"],
            }
        }


class GoogleSession(Protocol):
    """What Google API clients need: one account's tokens (see accounts.ServiceAuth)."""

    @property
    def email(self) -> str | None: ...

    def is_connected(self) -> bool: ...
    def granted_scopes(self) -> frozenset[str]: ...
    async def access_token(self) -> str: ...
    def access_token_sync(self) -> str: ...


BUILT_IN_CLIENT_FILE = Path(__file__).resolve().parents[2] / "resources" / "google_client.json"


@cache
def built_in_client() -> OAuthClient | None:
    """The publisher's client bundled with the app, if this build has one."""
    if not GOOGLE_PUBLISHER_SIGN_IN:
        return None
    try:
        return OAuthClient.parse(BUILT_IN_CLIENT_FILE.read_text(encoding="utf-8"))
    except (OSError, GoogleAuthError):
        return None


# Google never comes back to the app when it blocks an account (app not verified yet
# and the account isn't an approved tester, or the account's own security settings),
# so the user only sees a timeout here: say what the browser page meant.
SIGN_IN_FAILED = (
    "Google sign-in didn't finish. If Google said “Access blocked” or “This app is "
    "blocked”, this Google account isn't approved for the app yet: ask the person who "
    "gave you the app to add it as a tester, or try another Google account."
)
SIGN_IN_CANCELLED = "Sign-in cancelled."
SIGN_IN_DENIED = (
    "Google didn't give access: it was cancelled on Google's page, or Google blocked "
    "this account. If it said “This app is blocked”, ask the person who gave you the "
    "app to add this Google account as a tester, or try another Google account."
)

# Runs the browser sign-in; returns authorized-user JSON. The event stops it (Cancel).
# Injected for tests.
SignInRunner = Callable[[OAuthClient, Sequence[str], threading.Event], str]


def browser_sign_in(client: OAuthClient, scopes: Sequence[str], cancel: threading.Event) -> str:
    from google_auth_oauthlib.flow import InstalledAppFlow

    from shilex.integrations.google import loopback

    flow = InstalledAppFlow.from_client_config(
        client.flow_config(), scopes=list(scopes), autogenerate_code_verifier=True
    )
    try:
        redirect = loopback.wait_for_redirect(
            flow,
            cancel,
            SIGN_IN_TIMEOUT_S,
            "You're signed in. You can close this tab and return to the app.",
            # Always show Google's account chooser, so a second account can be added.
            prompt="select_account consent",
            access_type="offline",
        )
    except loopback.SignInCancelled:
        raise GoogleAuthError("cancelled", user_message=SIGN_IN_CANCELLED) from None
    except loopback.SignInTimedOut:
        raise GoogleAuthError("timed out", user_message=SIGN_IN_FAILED) from None
    if "error" in loopback.redirect_query(redirect):
        raise GoogleAuthError("access denied", user_message=SIGN_IN_DENIED)
    # oauthlib insists on https; the loopback redirect is http by design.
    flow.fetch_token(authorization_response=redirect.replace("http://", "https://", 1))
    creds = flow.credentials
    if not creds.refresh_token:
        raise GoogleAuthError(
            "no refresh token", user_message="Google didn't grant offline access."
        )
    return str(creds.to_json())


class GoogleAuth:
    def __init__(
        self,
        vault: CredentialStore,
        sign_in: SignInRunner = browser_sign_in,
        http: httpx.AsyncClient | None = None,
        token_key: CredentialKey = CredentialKey.GOOGLE_OAUTH_REFRESH,
        built_in: Callable[[], OAuthClient | None] | None = None,
    ) -> None:
        self._vault = vault
        self._built_in = built_in or (lambda: built_in_client())
        self.token_key = token_key  # which keychain item holds this account's token
        self._sign_in = sign_in
        self._http = http
        self._lock = threading.Lock()
        self._cancel = threading.Event()
        self._creds: Any = None
        self.email: str | None = None

    # -- client configuration --------------------------------------------------

    def has_client(self) -> bool:
        return self._vault.exists(CredentialKey.GOOGLE_OAUTH_CLIENT) or self._built_in() is not None

    def client(self) -> OAuthClient | None:
        raw = self._vault.get(CredentialKey.GOOGLE_OAUTH_CLIENT)
        return OAuthClient.parse(raw) if raw else self._built_in()

    def set_client(self, client: OAuthClient) -> None:
        self._vault.set(CredentialKey.GOOGLE_OAUTH_CLIENT, client.to_json())

    def own_client(self) -> bool:
        """The user's own Google project (not the app's built-in one)."""
        return self._vault.exists(CredentialKey.GOOGLE_OAUTH_CLIENT)

    def wanted_scopes(self) -> tuple[str, ...]:
        return FULL_SCOPES if self.own_client() else SCOPES

    # -- account ---------------------------------------------------------------

    def is_connected(self) -> bool:
        return self._vault.exists(self.token_key)

    def granted_scopes(self) -> frozenset[str]:
        info = self._token_info()
        return effective_scopes(frozenset(info.get("scopes") or [])) if info else frozenset()

    async def sign_in(self) -> str:
        client = self.client()
        if client is None:
            raise GoogleAuthError("no client", user_message="Add the Google OAuth client first.")
        try:
            self._cancel.clear()
            scopes = self.wanted_scopes()
            token_json = await asyncio.to_thread(self._sign_in, client, scopes, self._cancel)
        except GoogleAuthError:
            raise
        except Exception as exc:
            log.warning("google sign-in failed: %s", type(exc).__name__)
            raise GoogleAuthError(
                f"sign-in failed: {type(exc).__name__}",
                user_message=SIGN_IN_FAILED,
            ) from exc
        self._vault.set(self.token_key, token_json)
        with self._lock:
            self._creds = None
        self.email = await self._fetch_email()
        return self.email or "Google account"

    def cancel_sign_in(self) -> None:
        """Stop waiting for Google's page (it never answers when it blocks an account)."""
        self._cancel.set()

    async def sign_out(self) -> None:
        info = self._token_info()
        self._vault.delete(self.token_key)
        with self._lock:
            self._creds = None
        self.email = None
        token = (info or {}).get("refresh_token")
        if token:
            try:
                await self._client().post(_REVOKE_URL, data={"token": token}, timeout=10)
            except httpx.HTTPError:
                log.info("token revoke request failed; token removed locally anyway")

    def reload(self) -> None:
        """The stored token changed (e.g. moved from another slot)."""
        with self._lock:
            self._creds = None

    async def access_token(self) -> str:
        """A valid access token, refreshing when needed."""
        return await asyncio.to_thread(self.access_token_sync)

    async def refresh_email(self) -> str | None:
        if self.is_connected() and self.email is None:
            self.email = await self._fetch_email()
        return self.email

    # -- internals -------------------------------------------------------------

    def _token_info(self) -> dict[str, Any] | None:
        try:
            raw = self._vault.get(self.token_key)
        except CredentialStoreError:  # keychain refused: treat as not connected
            return None
        if not raw:
            return None
        try:
            data = json.loads(raw)
        except ValueError:
            return None
        return data if isinstance(data, dict) else None

    def access_token_sync(self) -> str:
        from google.auth.exceptions import RefreshError
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials

        with self._lock:
            if self._creds is None:
                info = self._token_info()
                if info is None:
                    raise NotConnectedError(
                        "google not connected", user_message="Connect your Google account first."
                    )
                self._creds = Credentials.from_authorized_user_info(info)  # type: ignore[no-untyped-call]
            creds = self._creds
            if not creds.valid:
                try:
                    creds.refresh(Request())
                except RefreshError as exc:
                    raise GoogleAuthError(
                        "refresh failed",
                        user_message="Google access expired or was revoked. Reconnect Google.",
                    ) from exc
            return str(creds.token)

    async def _fetch_email(self) -> str | None:
        try:
            token = await self.access_token()
            resp = await self._client().get(
                _USERINFO_URL, headers={"Authorization": f"Bearer {token}"}, timeout=10
            )
            resp.raise_for_status()
            email = resp.json().get("email")
            return str(email) if email else None
        except (httpx.HTTPError, ShilexError):
            log.info("could not read Google account email")
            return None

    def _client(self) -> httpx.AsyncClient:
        if self._http is None:
            self._http = httpx.AsyncClient()
        return self._http
