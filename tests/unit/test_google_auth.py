import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from shilex.credentials.redaction import SecretRegistry, redact
from shilex.credentials.store import CredentialKey, MemoryCredentialStore
from shilex.integrations.base import ConnectorState
from shilex.integrations.google.accounts import GoogleAccounts, ServiceAuth
from shilex.integrations.google.auth import (
    SCOPE_CALENDAR,
    SCOPE_GMAIL,
    SCOPE_GMAIL_READ,
    SCOPES,
    GoogleAuth,
    GoogleAuthError,
    OAuthClient,
)
from shilex.integrations.google.connectors import GoogleAccountConnector, GoogleServiceConnector

CLIENT = {
    "client_id": "123-abc.apps.googleusercontent.com",
    "client_secret": "GOCSPX-secretvalue123",
}


def token_json(scopes=SCOPES, refresh="1//refresh-token-abcdefghijklmnop"):
    return json.dumps(
        {
            "token": "ya29.access-token",
            "refresh_token": refresh,
            "client_id": CLIENT["client_id"],
            "client_secret": CLIENT["client_secret"],
            "token_uri": "https://oauth2.googleapis.com/token",
            "scopes": list(scopes),
            "expiry": (datetime.now(UTC) + timedelta(hours=1)).replace(tzinfo=None).isoformat()
            + "Z",
        }
    )


def make(sign_in_result=None, sign_in_error=None):
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if "userinfo" in str(request.url):
            assert request.headers["Authorization"] == "Bearer ya29.access-token"
            return httpx.Response(200, json={"email": "rahul@example.com"})
        return httpx.Response(200)

    def sign_in(client, scopes, cancel):
        assert client.client_id == CLIENT["client_id"] and "openid" in scopes
        if sign_in_error:
            raise sign_in_error
        return sign_in_result or token_json(scopes)  # Google grants what was asked

    vault = MemoryCredentialStore(SecretRegistry())
    accounts = GoogleAccounts(
        vault, sign_in=sign_in, http=httpx.AsyncClient(transport=httpx.MockTransport(handler))
    )
    make.accounts = accounts  # for tests that need the manager
    return accounts.first_slot, vault, calls


def test_client_parsing_accepts_downloaded_json_and_rejects_junk():
    downloaded = json.dumps({"installed": {**CLIENT, "project_id": "x"}})
    assert OAuthClient.parse(downloaded).client_id == CLIENT["client_id"]
    for bad in ("not json", json.dumps({"client_id": "x", "client_secret": "y"}), "{}"):
        with pytest.raises(GoogleAuthError):
            OAuthClient.parse(bad)


async def test_connect_flow_and_service_cards():
    auth, vault, calls = make()
    account = GoogleAccountConnector(make.accounts)
    gmail = GoogleServiceConnector(
        "gmail", "Gmail", "", SCOPE_GMAIL_READ, ServiceAuth(make.accounts, "gmail")
    )
    assert account.status().connect_kind == "oauth_google_setup"
    assert "personal Desktop OAuth client" in account.status().description
    assert gmail.status().state is ConnectorState.DISCONNECTED

    outcome = await account.connect(json.dumps(CLIENT))
    assert outcome.ok and "rahul@example.com" in outcome.detail
    assert vault.exists(CredentialKey.GOOGLE_OAUTH_CLIENT)
    assert account.status().state is ConnectorState.CONNECTED
    assert account.status().connect_kind == "oauth_google"
    assert "invite only" not in account.status().description  # the user's own project
    assert gmail.status().state is ConnectorState.CONNECTED
    assert (await account.test()).ok


async def test_missing_scope_needs_attention():
    auth, *_ = make(sign_in_result=token_json(scopes=("openid", SCOPE_GMAIL)))
    auth.set_client(OAuthClient(**CLIENT))
    await auth.sign_in()
    cal = GoogleServiceConnector("google_calendar", "Calendar", "", SCOPE_CALENDAR, auth)
    assert cal.status().state is ConnectorState.NEEDS_ATTENTION


async def test_sign_in_failure_stores_nothing():
    auth, vault, _ = make(sign_in_error=TimeoutError())
    outcome = await GoogleAccountConnector(make.accounts).connect(json.dumps(CLIENT))
    assert not outcome.ok and "didn't finish" in outcome.detail and "tester" in outcome.detail
    assert not vault.exists(CredentialKey.GOOGLE_OAUTH_REFRESH)


async def test_sign_out_revokes_and_forgets():
    auth, vault, calls = make()
    auth.set_client(OAuthClient(**CLIENT))
    await auth.sign_in()
    await auth.sign_out()
    assert not auth.is_connected() and auth.email is None
    revoke = [c for c in calls if "revoke" in str(c.url)]
    assert revoke and b"refresh-token" in revoke[0].content
    assert vault.exists(CredentialKey.GOOGLE_OAUTH_CLIENT)  # client kept for next sign-in


async def test_access_token_requires_connection():
    auth, *_ = make()
    from shilex.core.errors import NotConnectedError

    with pytest.raises(NotConnectedError):
        await auth.access_token()


def test_google_secrets_are_redacted():
    text = "client GOCSPX-secretvalue123 refresh 1//refresh-token-abcdefghijklmnop access ya29.abc"
    out = redact(text, SecretRegistry())
    assert "GOCSPX-secret" not in out and "1//refresh" not in out and "ya29.abc" not in out


def _token(email_scopes):
    return token_json(scopes=email_scopes)


async def test_several_accounts_each_service_follows_its_choice():
    emails = iter(["harshil@example.com", "work@studio.in"])
    tokens = {}
    vault = MemoryCredentialStore(SecretRegistry())

    def sign_in(client, scopes, cancel):
        email = next(emails)
        tokens[email] = token_json()
        return tokens[email]

    def handler(request: httpx.Request) -> httpx.Response:
        # userinfo answers with the account whose token was used last
        return httpx.Response(200, json={"email": handler.email})

    handler.email = ""
    choice = {"calendar": "work@studio.in"}
    accounts = GoogleAccounts(
        vault,
        choice=lambda svc: choice.get(svc, ""),
        sign_in=sign_in,
        http=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )
    accounts.set_client(OAuthClient(**CLIENT))
    handler.email = "harshil@example.com"
    assert await accounts.add() == "harshil@example.com"
    handler.email = "work@studio.in"
    assert await accounts.add() == "work@studio.in"
    assert accounts.emails() == ["harshil@example.com", "work@studio.in"]
    assert vault.exists(CredentialKey.GOOGLE_OAUTH_REFRESH_2)

    gmail, calendar = ServiceAuth(accounts, "gmail"), ServiceAuth(accounts, "calendar")
    assert gmail.email == "harshil@example.com"  # no choice: first account
    assert calendar.email == "work@studio.in"
    choice["calendar"] = "gone@example.com"  # unknown choice falls back to the first account
    assert calendar.email == "harshil@example.com"

    await accounts.remove("harshil@example.com")
    assert accounts.emails() == ["work@studio.in"] and gmail.email == "work@studio.in"


async def test_signing_in_the_same_account_again_refreshes_it():
    vault = MemoryCredentialStore(SecretRegistry())
    accounts = GoogleAccounts(
        vault,
        sign_in=lambda client, scopes, cancel: token_json(),
        http=httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda r: httpx.Response(200, json={"email": "harshil@example.com"})
            )
        ),
    )
    accounts.set_client(OAuthClient(**CLIENT))
    await accounts.add()
    await accounts.add()  # e.g. "Reconnect" to grant YouTube: same account chosen
    assert accounts.emails() == ["harshil@example.com"]
    assert not vault.exists(CredentialKey.GOOGLE_OAUTH_REFRESH_2)


async def test_google_card_offers_fix_access_only_when_needed():

    full = MemoryCredentialStore(SecretRegistry())
    accounts = GoogleAccounts(
        full,
        sign_in=lambda client, scopes, cancel: token_json(scopes=tuple(scopes)),
        http=httpx.AsyncClient(
            transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"email": "a@x.in"}))
        ),
    )
    accounts.set_client(OAuthClient(**CLIENT))
    card = GoogleAccountConnector(accounts)
    assert card.status().can_connect  # nothing connected yet: Connect
    await accounts.add()
    assert card.status().state is ConnectorState.CONNECTED and not card.status().can_connect

    old = GoogleAccounts(
        MemoryCredentialStore(SecretRegistry()),
        sign_in=lambda client, scopes, cancel: token_json(scopes=("openid", SCOPE_GMAIL)),
        http=httpx.AsyncClient(
            transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"email": "b@x.in"}))
        ),
    )
    old.set_client(OAuthClient(**CLIENT))
    await old.add()
    status = GoogleAccountConnector(old).status()
    assert status.state is ConnectorState.NEEDS_ATTENTION and status.can_connect
    assert "needs new permissions" in status.detail


async def test_built_in_client_means_users_just_sign_in(monkeypatch):
    monkeypatch.setattr(
        "shilex.integrations.google.auth.built_in_client", lambda: OAuthClient(**CLIENT)
    )
    auth, vault, _calls = make()
    account = GoogleAccountConnector(make.accounts)
    assert account.status().connect_kind == "oauth_google"  # no client setup step
    outcome = await account.connect("")
    assert outcome.ok and "rahul@example.com" in outcome.detail
    assert not vault.exists(CredentialKey.GOOGLE_OAUTH_CLIENT)  # nothing copied to the vault


def test_a_users_own_client_wins_over_the_built_in_one(monkeypatch):
    built_in = OAuthClient("999-builtin.apps.googleusercontent.com", "GOCSPX-builtin")
    monkeypatch.setattr("shilex.integrations.google.auth.built_in_client", lambda: built_in)
    auth, vault, _calls = make()
    assert auth.client() == built_in
    vault.set(CredentialKey.GOOGLE_OAUTH_CLIENT, json.dumps(CLIENT))
    assert auth.client() == OAuthClient(**CLIENT)


async def test_the_apps_own_sign_in_asks_only_to_send_gmail_and_an_own_project_gets_it_all():
    from shilex.integrations.google.auth import FULL_SCOPES, SCOPE_GMAIL, SCOPE_GMAIL_SEND

    asked: list[tuple[str, ...]] = []

    def sign_in(client, scopes, cancel):
        asked.append(tuple(scopes))
        return token_json(scopes)

    http = httpx.AsyncClient(
        transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"email": "a@x.in"}))
    )
    built_in = GoogleAuth(
        MemoryCredentialStore(SecretRegistry()), sign_in, http,
        built_in=lambda: OAuthClient(**CLIENT),
    )  # fmt: skip
    await built_in.sign_in()
    assert SCOPE_GMAIL not in asked[0] and SCOPE_GMAIL_SEND in asked[0]
    assert SCOPE_GMAIL not in built_in.granted_scopes()
    own = GoogleAuth(MemoryCredentialStore(SecretRegistry()), sign_in, http)
    own.set_client(OAuthClient(**CLIENT))
    await own.sign_in()
    assert asked[1] == FULL_SCOPES and SCOPE_GMAIL_SEND in own.granted_scopes()
