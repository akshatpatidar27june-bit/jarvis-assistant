"""Google sign-in can always be cancelled, and a refusal on Google's page is explained."""

from __future__ import annotations

import asyncio
import threading
import urllib.request

import httpx
import pytest

from shilex.credentials.redaction import SecretRegistry
from shilex.credentials.store import MemoryCredentialStore
from shilex.integrations.google import auth, loopback
from shilex.integrations.google.accounts import GoogleAccounts
from shilex.integrations.google.auth import GoogleAuthError, OAuthClient
from shilex.integrations.google.connectors import GoogleAccountConnector

CLIENT = OAuthClient(client_id="123-abc.apps.googleusercontent.com", client_secret="x")


class FakeFlow:
    redirect_uri = ""

    def authorization_url(self, **kwargs):
        return "https://accounts.google.com/o/oauth2/auth?x=1", "state"


def test_waiting_for_google_stops_on_cancel():
    cancel = threading.Event()
    threading.Timer(0.3, cancel.set).start()  # Google blocked the account: it never redirects
    with pytest.raises(loopback.SignInCancelled):
        loopback.wait_for_redirect(FakeFlow(), cancel, 30, "ok", open_url=lambda url: None)


def test_waiting_gives_up_after_the_timeout():
    with pytest.raises(loopback.SignInTimedOut):
        loopback.wait_for_redirect(FakeFlow(), threading.Event(), 0.3, "ok", open_url=lambda u: 0)


@pytest.mark.parametrize("query", ["code=abc&state=state", "error=access_denied&state=state"])
def test_googles_redirect_is_returned(query):
    flow = FakeFlow()

    def browser(_url):  # the "browser" follows Google's redirect back to the app
        def follow():
            try:
                urllib.request.urlopen(f"{flow.redirect_uri}favicon.ico")
            except OSError:
                pass  # 404: not the redirect, the app keeps waiting
            try:
                urllib.request.urlopen(f"{flow.redirect_uri}?code=wrong&state=wrong")
            except OSError:
                pass
            urllib.request.urlopen(f"{flow.redirect_uri}?{query}").read()

        threading.Thread(target=follow).start()

    got = loopback.wait_for_redirect(flow, threading.Event(), 10, "ok", open_url=browser)
    assert flow.redirect_uri.startswith("http://127.0.0.1:") and got.endswith(query)


def test_a_refusal_on_googles_page_is_explained(monkeypatch):
    monkeypatch.setattr(
        loopback, "wait_for_redirect", lambda *a, **k: "http://127.0.0.1:1/?error=access_denied"
    )
    with pytest.raises(GoogleAuthError) as caught:
        auth.browser_sign_in(CLIENT, ["openid"], threading.Event())
    assert "This app is blocked" in caught.value.user_message


async def test_cancel_ends_a_pending_sign_in():
    started = threading.Event()

    def sign_in(client, scopes, cancel):  # like the real one: waits until cancelled
        started.set()
        if not cancel.wait(10):
            raise AssertionError("never cancelled")
        raise GoogleAuthError("cancelled", user_message=auth.SIGN_IN_CANCELLED)

    accounts = GoogleAccounts(
        MemoryCredentialStore(SecretRegistry()),
        sign_in=sign_in,
        http=httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(200))),
    )
    accounts.set_client(CLIENT)
    card = GoogleAccountConnector(accounts)
    pending = asyncio.create_task(card.connect())
    await asyncio.to_thread(started.wait, 5)
    card.cancel()
    outcome = await asyncio.wait_for(pending, 5)
    assert not outcome.ok and outcome.detail == "Sign-in cancelled."
    assert not accounts.any_connected()
