"""HTTPS + WebSocket server for the phone remote.

GET /       the phone web app (one static page, no third-party scripts)
WS  /ws     JSON messages; the first must be "pair" (one-time code from the
            QR) or "hello" (device token). Anything else closes the socket.

After that the phone receives the assistant's state whenever it changes and
may send: "command" (typed text), "approve"/"deny" (a pending confirmation)
and "mic". Approvals go through the REMOTE resolver, so the confirmation
engine applies the same rules as for clicks; the model can't approve.
"""

from __future__ import annotations

import asyncio
import json
import logging
import ssl
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from http import HTTPStatus
from importlib import resources
from typing import Any, Protocol

from websockets.asyncio.server import Server, ServerConnection, serve
from websockets.datastructures import Headers
from websockets.exceptions import ConnectionClosed
from websockets.http11 import Request, Response

from shilex.remote.pairing import Device, Pairing

log = logging.getLogger(__name__)

AUTH_TIMEOUT_S = 10.0
MAX_MESSAGE = 16 * 1024
COMMAND_MAX_CHARS = 500
_SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; "
    "script-src 'self' 'unsafe-inline'; connect-src 'self' wss:; img-src 'self' data:",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}


class Backend(Protocol):
    def state(self) -> dict[str, Any]: ...
    async def command(self, text: str) -> bool: ...
    def resolve(self, request_id: str, approve: bool) -> bool: ...
    async def toggle_mic(self) -> None: ...


@dataclass(eq=False)  # compared and hashed by identity (kept in a set)
class _Client:
    socket: ServerConnection
    device: Device


def _page() -> bytes:
    return resources.files("shilex.remote").joinpath("web/index.html").read_bytes()


class RemoteServer:
    def __init__(self, pairing: Pairing, backend: Backend, assistant_name: str) -> None:
        self._pairing = pairing
        self._backend = backend
        self._name = assistant_name
        self._server: Server | None = None
        self._clients: set[_Client] = set()
        self._push_pending = False
        self._sends: set[asyncio.Task[None]] = set()
        self.on_paired: Callable[[Device], Awaitable[None]] | None = None

    @property
    def running(self) -> bool:
        return self._server is not None

    @property
    def connected(self) -> int:
        return len(self._clients)

    async def start(self, host: str, port: int, tls: ssl.SSLContext) -> None:
        if self._server is not None:
            return
        self._server = await serve(
            self._handle,
            host,
            port,
            ssl=tls,
            process_request=self._http,
            max_size=MAX_MESSAGE,
            server_header=None,
        )
        log.info("phone remote listening on port %s", port)

    async def stop(self) -> None:
        server, self._server = self._server, None
        if server is not None:
            server.close()
            await server.wait_closed()
            log.info("phone remote stopped")

    async def disconnect(self, device_id: str) -> None:
        for client in [c for c in self._clients if c.device.id == device_id]:
            await client.socket.close(4001, "removed")

    def state_changed(self) -> None:
        """Coalesce bursts of events into one push."""
        if self._push_pending or not self._clients:
            return
        self._push_pending = True
        asyncio.get_running_loop().call_later(0.15, self._push_all)

    # -- internals ---------------------------------------------------------------

    def _http(self, connection: ServerConnection, request: Request) -> Response | None:
        if request.path == "/ws":
            # Only our own page may open the socket (blocks other sites in the
            # phone's browser from talking to JARVIS).
            origin, host = request.headers.get("Origin", ""), request.headers.get("Host", "")
            if origin != f"https://{host}":
                log.info("phone remote: refused socket from origin %r (host %r)", origin, host)
                return connection.respond(HTTPStatus.FORBIDDEN, "Forbidden\n")
            return None  # continue with the WebSocket handshake
        if request.path in ("/", "/index.html"):
            headers = Headers({"Content-Type": "text/html; charset=utf-8", **_SECURITY_HEADERS})
            return Response(200, "OK", headers, _page())
        return connection.respond(HTTPStatus.NOT_FOUND, "Not found\n")

    async def _handle(self, socket: ServerConnection) -> None:
        device = await self._authenticate(socket)
        if device is None:
            return
        client = _Client(socket, device)
        self._clients.add(client)
        try:
            await self._send(client, {"type": "state", **self._backend.state()})
            async for raw in socket:
                await self._on_message(client, raw)
        except ConnectionClosed:
            pass
        finally:
            self._clients.discard(client)

    async def _authenticate(self, socket: ServerConnection) -> Device | None:
        try:
            async with asyncio.timeout(AUTH_TIMEOUT_S):
                first = json.loads(await socket.recv())
        except (TimeoutError, ValueError, ConnectionClosed):
            await socket.close(4000, "auth required")
            return None
        device: Device | None = None
        if first.get("type") == "pair":
            token = await self._pairing.redeem(
                str(first.get("code", "")), str(first.get("name", ""))
            )
            if token is not None:
                device = await self._pairing.verify(token)
                await socket.send(json.dumps({"type": "paired", "token": token}))
                if device is not None and self.on_paired is not None:
                    await self.on_paired(device)
        elif first.get("type") == "hello":
            device = await self._pairing.verify(str(first.get("token", "")))
        if device is None:
            await socket.send(json.dumps({"type": "error", "code": "not_paired"}))
            await socket.close(4003, "not paired")
            return None
        log.info("phone connected: %s", device.name)
        return device

    async def _on_message(self, client: _Client, raw: str | bytes) -> None:
        try:
            msg = json.loads(raw)
        except ValueError:
            return
        kind = msg.get("type")
        if kind == "command":
            text = str(msg.get("text", ""))[:COMMAND_MAX_CHARS].strip()
            ok = bool(text) and await self._backend.command(text)
            await self._send(client, {"type": "ack", "ok": ok})
        elif kind in ("approve", "deny"):
            ok = self._backend.resolve(str(msg.get("id", "")), kind == "approve")
            log.info("phone %s %s (%s)", client.device.name, kind, "ok" if ok else "refused")
            await self._send(client, {"type": "ack", "ok": ok})
        elif kind == "mic":
            await self._backend.toggle_mic()

    def _push_all(self) -> None:
        self._push_pending = False
        message = {"type": "state", **self._backend.state()}
        for client in list(self._clients):
            task = asyncio.get_running_loop().create_task(self._send(client, message))
            self._sends.add(task)
            task.add_done_callback(self._sends.discard)

    async def _send(self, client: _Client, message: dict[str, Any]) -> None:
        try:
            await client.socket.send(json.dumps(message, ensure_ascii=False))
        except ConnectionClosed:
            self._clients.discard(client)
