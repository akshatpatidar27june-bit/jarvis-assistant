"""Connection cards for the Google account and the services that use it."""

from __future__ import annotations

from shilex.core.errors import ShilexError
from shilex.integrations.base import ConnectorState, ConnectorStatus, TestOutcome
from shilex.integrations.google.accounts import GoogleAccounts, ServiceAuth
from shilex.integrations.google.auth import (
    SCOPE_CALENDAR,
    SCOPE_CONTACTS,
    SCOPE_GMAIL_COMPOSE,
    SCOPE_GMAIL_READ,
    SCOPE_YOUTUBE,
    GoogleSession,
    OAuthClient,
)

# The app's Google project is in Testing until Google verifies it (docs/GOOGLE_VERIFICATION.md):
# only people added as testers can sign in; others see "Access blocked".
INVITE_ONLY = (
    " · invite only for now: works for people added as testers until Google verifies the app"
)


class GoogleAccountConnector:
    """Sign in with Google (OAuth); several accounts possible. ``connect(secret)``
    optionally carries the OAuth client JSON the first time."""

    id = "google"

    def __init__(self, accounts: GoogleAccounts) -> None:
        self._accounts = accounts
        self._problem = ""

    def _missing_permissions(self) -> str:
        """An account signed in before a newer feature needed more access."""
        for account in self._accounts.accounts():
            if not set(account.wanted_scopes()) <= set(account.granted_scopes()):
                return f"{account.email or 'An account'} needs new permissions — Fix access"
        return ""

    def status(self) -> ConnectorStatus:
        connected = self._accounts.any_connected()
        problem = self._problem or (self._missing_permissions() if connected else "")
        if connected:
            state = ConnectorState.NEEDS_ATTENTION if problem else ConnectorState.CONNECTED
            detail = problem or "Signed in as " + ", ".join(self._accounts.emails())
        else:
            state = ConnectorState.DISCONNECTED
            detail = (
                "Sign in to use Gmail, Calendar and Contacts"
                if self._accounts.has_client()
                else ("Needs a Google OAuth client (one-time setup)")
            )
        suffix = ""
        if not self._accounts.has_client():
            suffix = " · personal Desktop OAuth client required"
        elif not self._accounts.first_slot.own_client():
            suffix = INVITE_ONLY
        return ConnectorStatus(
            id=self.id,
            name="Google accounts" if len(self._accounts.emails()) > 1 else "Google account",
            description="Gmail, Calendar, Contacts and YouTube via Google sign-in" + suffix,
            state=state,
            detail=detail,
            # When everything works, there's nothing to reconnect: use Add account.
            can_connect=not connected or bool(problem),
            can_disconnect=connected,
            can_test=connected,
            connect_kind="oauth_google" if self._accounts.has_client() else "oauth_google_setup",
        )

    async def connect(self, secret: str | None = None) -> TestOutcome:
        try:
            if secret:
                self._accounts.set_client(OAuthClient.parse(secret))
            who = await self._accounts.add()
        except ShilexError as exc:
            return TestOutcome(False, exc.user_message)
        self._problem = ""
        return TestOutcome(True, f"Signed in as {who}")

    def cancel(self) -> None:
        """Cancel pressed while Google's page is open: the pending connect() ends."""
        self._accounts.cancel_sign_in()

    async def disconnect(self) -> None:
        for email in self._accounts.emails():
            await self._accounts.remove(email)
        self._problem = ""

    async def test(self) -> TestOutcome:
        for account in self._accounts.accounts():
            try:
                await account.access_token()
            except ShilexError as exc:
                self._problem = f"{account.email}: {exc.user_message}"
                return TestOutcome(False, self._problem)
        self._problem = ""
        await self._accounts.load_emails()
        return TestOutcome(True, "Working · " + ", ".join(self._accounts.emails()))


class GoogleServiceConnector:
    """Gmail / Calendar card: available when the Google account grants its scope."""

    def __init__(self, connector_id: str, name: str, description: str, scope: str,
                 auth: GoogleSession, fuller: tuple[str, str] | None = None) -> None:  # fmt: skip
        self.id = connector_id
        self._name = name
        self._description = description
        self._scope = scope
        self._auth = auth
        self._fuller = fuller  # (scope, note shown while only the basic access is granted)

    def status(self) -> ConnectorStatus:
        if not self._auth.is_connected():
            state, detail = ConnectorState.DISCONNECTED, "Connect your Google account"
        elif self._scope not in self._auth.granted_scopes():
            state, detail = (
                ConnectorState.NEEDS_ATTENTION,
                "Permission not granted — reconnect Google",
            )
        else:
            state, detail = (
                ConnectorState.CONNECTED,
                f"Via {self._auth.email or 'your Google account'}",
            )
            if self._fuller and self._fuller[0] not in self._auth.granted_scopes():
                detail += f" · {self._fuller[1]}"
        return ConnectorStatus(
            id=self.id,
            name=self._name,
            description=self._description,
            state=state,
            detail=detail,
            can_connect=state is not ConnectorState.CONNECTED,
            connect_kind="via_google",
        )

    async def connect(self, secret: str | None = None) -> TestOutcome:
        return TestOutcome(False, "Connect the Google account card instead.")

    async def disconnect(self) -> None:
        return None

    async def test(self) -> TestOutcome:
        status = self.status()
        return TestOutcome(status.state is ConnectorState.CONNECTED, status.detail)


def google_connectors(
    accounts: GoogleAccounts,
) -> list[GoogleAccountConnector | GoogleServiceConnector]:
    """The Google accounts card plus one card per Google service."""
    services = (
        (
            "gmail",
            "gmail",
            "Gmail",
            "Read email, summarize it locally, and save reply drafts",
            SCOPE_GMAIL_READ,
        ),
        ("google_calendar", "calendar", "Google Calendar", "Events and reminders", SCOPE_CALENDAR),
        (
            "google_contacts",
            "contacts",
            "Google Contacts",
            "Find people (read-only)",
            SCOPE_CONTACTS,
        ),
        ("youtube", "youtube", "YouTube", "Find songs to play (read-only)", SCOPE_YOUTUBE),
    )
    return [
        GoogleAccountConnector(accounts),
        *(
            GoogleServiceConnector(
                cid,
                name,
                desc,
                scope,
                ServiceAuth(accounts, service),
                (SCOPE_GMAIL_COMPOSE, "draft permission missing") if cid == "gmail" else None,
            )
            for cid, service, name, desc, scope in services
        ),
    ]
