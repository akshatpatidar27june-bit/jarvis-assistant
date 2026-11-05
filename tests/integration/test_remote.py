"""Phone remote end to end: real HTTPS/WebSocket server on localhost."""

import asyncio
import json
import socket
import ssl

import pytest
from websockets.asyncio.client import connect
from websockets.exceptions import InvalidStatus

from shilex.app.core import CoreOptions
from shilex.app.paths import AppPaths
from shilex.app.runtime import CoreRuntime
from shilex.safety.confirmation import ConfirmationState


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture
def runtime(tmp_path):
    rt = CoreRuntime(
        CoreOptions(
            paths=AppPaths.under(tmp_path), provider="scripted", memory_vault=True, audio=False
        )
    )
    rt.start()
    port = free_port()
    rt.submit(lambda g: _enable(g, port)).result(10)
    yield rt, port
    rt.stop()


async def _enable(gateway, port):
    def mutate(s):
        s.remote.enabled = True
        s.remote.port = port

    gateway._core.settings.update(mutate)
    await gateway.remote.apply_settings()


def tls_client():
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE  # self-signed, as on a real phone after "visit anyway"
    return ctx


async def open_ws(port, origin=None):
    return await connect(
        f"wss://127.0.0.1:{port}/ws",
        ssl=tls_client(),
        origin=origin or f"https://127.0.0.1:{port}",
    )


async def recv(ws, kind):
    while True:
        msg = json.loads(await asyncio.wait_for(ws.recv(), 5))
        if msg["type"] == kind:
            return msg


def run(coro):
    return asyncio.run(coro)


def test_pair_then_approve_from_phone(runtime):
    rt, port = runtime
    info = rt.submit(lambda g: g.remote_pairing()).result(5)
    code = info["url"].split("#pair=")[1]
    assert info["qr"].startswith("data:image/svg+xml")

    async def phone():
        ws = await open_ws(port)
        await ws.send(json.dumps({"type": "pair", "code": code, "name": "iPhone"}))
        token = (await recv(ws, "paired"))["token"]
        state = await recv(ws, "state")
        assert state["name"] and state["pending"] == []
        await ws.close()
        return token

    token = run(phone())
    devices = rt.submit(lambda g: g.remote_overview()).result(5)["devices"]
    assert [d["name"] for d in devices] == ["iPhone"]

    # The phone can reconnect later with its token.
    async def again():
        ws = await open_ws(port)
        await ws.send(json.dumps({"type": "hello", "token": token}))
        await recv(ws, "state")
        await ws.close()

    run(again())

    # The code is single-use.
    async def reuse():
        ws = await open_ws(port)
        await ws.send(json.dumps({"type": "pair", "code": code, "name": "Thief"}))
        msg = await recv(ws, "error")
        assert msg["code"] == "not_paired"

    run(reuse())


def test_strangers_and_removed_phones_are_refused(runtime):
    rt, port = runtime

    async def no_auth():
        ws = await open_ws(port)
        await ws.send(json.dumps({"type": "hello", "token": "made-up"}))
        assert (await recv(ws, "error"))["code"] == "not_paired"

    run(no_auth())

    async def other_site():
        with pytest.raises(InvalidStatus):
            await open_ws(port, origin="https://evil.example")

    run(other_site())

    code = rt.submit(lambda g: g.remote_pairing()).result(5)["url"].split("#pair=")[1]

    async def pair():
        ws = await open_ws(port)
        await ws.send(json.dumps({"type": "pair", "code": code, "name": "Old phone"}))
        token = (await recv(ws, "paired"))["token"]
        await ws.close()
        return token

    token = run(pair())
    device_id = rt.submit(lambda g: g.remote_overview()).result(5)["devices"][0]["id"]
    rt.submit(lambda g: g.remote_remove(device_id)).result(5)

    async def removed():
        ws = await open_ws(port)
        await ws.send(json.dumps({"type": "hello", "token": token}))
        assert (await recv(ws, "error"))["code"] == "not_paired"

    run(removed())


def test_phone_approval_uses_remote_origin(runtime):
    rt, _port = runtime
    core = rt.core
    remote = rt.gateway.remote

    async def scenario():
        from shilex.safety.confirmation import ConfirmationPreview
        from shilex.safety.risk import OriginKind, RiskLevel

        resolved = []
        core.bus.subscribe(
            lambda e: resolved.append(e.payload.request), types={"confirmation.resolved"}
        )
        pending = core.confirmations.request(
            tool_id="whatsapp.send",
            risk=RiskLevel.EXTERNAL_COMMS,
            preview=ConfirmationPreview(title="Send WhatsApp message to Papa"),
            args_digest="x",
            allowed_origins=frozenset({OriginKind.DESKTOP, OriginKind.REMOTE}),
            timeout_s=30,
        )
        state = remote.state()
        assert state["pending"][0]["phone_ok"] is True
        assert remote.resolve(pending.id, True) is True
        await asyncio.sleep(0.05)
        return resolved

    resolved = asyncio.run_coroutine_threadsafe(scenario(), rt._loop).result(5)
    assert resolved[0].state is ConfirmationState.APPROVED
    assert resolved[0].resolved_by.value == "remote"
