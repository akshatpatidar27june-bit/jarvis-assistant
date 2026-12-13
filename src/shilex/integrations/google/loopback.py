"""The browser half of Google sign-in, cancellable (the library's version isn't).

Google's page redirects back to a one-shot server on 127.0.0.1. When Google blocks
an account ("This app is blocked") it never redirects, so the wait must be stoppable
from the app: the server polls every POLL_S and gives up when ``cancel`` is set.
"""

from __future__ import annotations

import secrets
import socket
import threading
import time
import webbrowser
import wsgiref.simple_server
import wsgiref.util
from collections.abc import Callable, Iterable
from typing import Any
from urllib.parse import parse_qs, urlsplit

POLL_S = 0.25


class SignInCancelled(Exception):
    pass


class SignInTimedOut(Exception):
    pass


class _Server(wsgiref.simple_server.WSGIServer):
    allow_reuse_address = False

    def server_bind(self) -> None:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):  # Windows: no other app may share the port
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


class _QuietHandler(wsgiref.simple_server.WSGIRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        pass  # the redirect URL carries the one-time code: keep it out of the logs


def redirect_query(uri: str) -> dict[str, list[str]]:
    return parse_qs(urlsplit(uri).query)


def wait_for_redirect(
    flow: Any,
    cancel: threading.Event,
    timeout_s: float,
    success_message: str,
    open_url: Callable[[str], object] = lambda url: webbrowser.open(url, new=1, autoraise=True),
    **auth_kwargs: Any,
) -> str:
    """Open Google's page and return the URL it redirected back to.
    Raises SignInCancelled or SignInTimedOut."""
    got: list[str] = []
    expected_state = ""

    def app(environ: dict[str, Any], start_response: Callable[..., Any]) -> Iterable[bytes]:
        uri = wsgiref.util.request_uri(environ)
        query = redirect_query(uri)
        states = query.get("state", [])
        parsed = urlsplit(uri)
        expected = urlsplit(flow.redirect_uri)
        if (
            environ["REQUEST_METHOD"] != "GET"
            or (parsed.scheme, parsed.netloc, parsed.path)
            != (expected.scheme, expected.netloc, expected.path)
            or len(states) != 1
            or not secrets.compare_digest(states[0].encode(), expected_state.encode())
            or ("code" in query) == ("error" in query)
        ):
            start_response("404 Not Found", [("Content-type", "text/plain")])
            return [b""]
        got.append(uri)
        start_response("200 OK", [("Content-type", "text/plain; charset=utf-8")])
        return [success_message.encode("utf-8")]

    # Loopback IP, not "localhost": the listener is IPv4-only and some browsers try
    # ::1 first for "localhost" and show "refused to connect" (seen on 2026-10-13).
    server = wsgiref.simple_server.make_server(
        "127.0.0.1", 0, app, server_class=_Server, handler_class=_QuietHandler
    )
    try:
        flow.redirect_uri = f"http://127.0.0.1:{server.server_port}/"
        url, expected_state = flow.authorization_url(**auth_kwargs)
        open_url(url)
        server.timeout = POLL_S
        deadline = time.monotonic() + timeout_s
        while not got:
            if cancel.is_set():
                raise SignInCancelled
            if time.monotonic() > deadline:
                raise SignInTimedOut
            server.handle_request()
    finally:
        server.server_close()
    return got[0]
