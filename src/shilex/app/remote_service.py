"""Runs the phone remote: pairing, the HTTPS/WebSocket server, and what a
paired phone may see and do (status, approvals, typed commands, mic)."""

from __future__ import annotations

import asyncio
import logging
from collections import deque
from typing import TYPE_CHECKING, Any

from shilex.ai.events import TranscriptUpdated
from shilex.branding import ASSISTANT_NAME
from shilex.core.events import Event
from shilex.remote import tls
from shilex.remote.pairing import Device, Pairing
from shilex.remote.server import RemoteServer
from shilex.safety.risk import OriginKind

if TYPE_CHECKING:
    from shilex.app.core import Core
    from shilex.app.gateway import CommandGateway

log = logging.getLogger(__name__)

_PUSH_ON = {
    "confirmation.requested",
    "confirmation.resolved",
    "task.updated",
    "assistant.state_changed",
    "connection.state_changed",
    "conversation.activity",
}


class RemoteService:
    def __init__(self, core: Core, gateway: CommandGateway) -> None:
        self._core = core
        self._gateway = gateway
        loop = asyncio.get_running_loop()
        owner = core.auth.current_session().profile.local_id
        self.pairing = Pairing(core.db, owner, core.clock, loop.time)
        self.server = RemoteServer(self.pairing, self, ASSISTANT_NAME)
        self.server.on_paired = self._paired
        self._transcript: deque[dict[str, str]] = deque(maxlen=12)
        self._cert_dir = core.options.paths.data_dir / "remote"
        core.bus.subscribe(self._on_event, types=_PUSH_ON | {TranscriptUpdated.event_type})
        core.bus.subscribe(
            lambda _e: self._schedule(self.apply_settings()), types={"settings.changed"}
        )
        self._tasks: set[asyncio.Task[None]] = set()
        self._lock = asyncio.Lock()

    # -- lifecycle --------------------------------------------------------------

    async def apply_settings(self) -> None:
        async with self._lock:  # settings events can arrive in bursts
            await self._apply()

    async def _apply(self) -> None:
        settings = self._core.settings.current.remote
        if settings.enabled and not self.server.running:
            cert, key = await asyncio.to_thread(
                tls.ensure_certificate, self._cert_dir, ASSISTANT_NAME
            )
            try:
                await self.server.start("0.0.0.0", settings.port, tls.server_context(cert, key))  # noqa: S104 (LAN by design)
            except OSError as exc:
                log.warning("phone remote could not start: %s", exc)
                self._gateway.post_notice(
                    "warning", f"Phone remote couldn't start: port {settings.port} is in use."
                )
        elif not settings.enabled and self.server.running:
            await self.server.stop()

    async def stop(self) -> None:
        await self.server.stop()

    # -- for the desktop UI -------------------------------------------------------

    async def pairing_info(self) -> dict[str, Any]:
        settings = self._core.settings.current.remote
        cert, _key = await asyncio.to_thread(tls.ensure_certificate, self._cert_dir, ASSISTANT_NAME)
        url = f"https://{tls.lan_address()}:{settings.port}/#pair={self.pairing.new_code()}"
        return {"url": url, "qr": _qr_svg(url), "fingerprint": tls.fingerprint(cert)}

    async def overview(self) -> dict[str, Any]:
        devices = await self.pairing.devices()
        return {
            "enabled": self._core.settings.current.remote.enabled,
            "running": self.server.running,
            "connected": self.server.connected,
            "address": f"https://{tls.lan_address()}:{self._core.settings.current.remote.port}",
            "devices": [vars(d) for d in devices],
        }

    async def remove(self, device_id: str) -> None:
        await self.pairing.revoke(device_id)
        await self.server.disconnect(device_id)

    # -- Backend for the server ----------------------------------------------------

    def state(self) -> dict[str, Any]:
        core = self._core
        pending = [
            {
                "id": c.id,
                "title": c.preview.title,
                "summary": c.preview.summary,
                "warning": c.preview.warning or "",
                "fields": [{"label": f.label, "value": f.value} for f in c.preview.fields],
                "phone_ok": OriginKind.REMOTE in c.allowed_origins,
            }
            for c in core.confirmations.pending()
        ]
        tasks = [
            {"title": t.title, "state": t.state.value}
            for t in [*core.tasks.active(), *core.tasks.recent()][:5]
        ]
        return {
            "name": ASSISTANT_NAME,
            "assistant": core.state.state.value,
            "connection": core.supervisor.state.value,
            "listening": bool(core.voice and core.voice.listening),
            "pending": pending,
            "tasks": tasks,
            "transcript": list(self._transcript),
        }

    async def command(self, text: str) -> bool:
        return await self._gateway.send_text(text)

    def resolve(self, request_id: str, approve: bool) -> bool:
        resolver = self._core.remote_resolver
        result = (
            resolver.approve(request_id, {"via": "phone"})
            if approve
            else resolver.reject(request_id, {"via": "phone"})
        )
        return result.ok

    async def toggle_mic(self) -> None:
        await self._gateway.toggle_listening()

    # -- internals ------------------------------------------------------------------

    def _on_event(self, event: Event) -> None:
        payload = event.payload
        if isinstance(payload, TranscriptUpdated):
            if not payload.final or payload.role == "notice":
                return
            self._transcript.append({"role": payload.role, "text": payload.text[:400]})
        self.server.state_changed()

    async def _paired(self, device: Device) -> None:
        self._gateway.post_notice("info", f"📱 {device.name} is now paired with {ASSISTANT_NAME}.")

    def _schedule(self, coro: Any) -> None:
        task = asyncio.get_running_loop().create_task(coro)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)


def _qr_svg(url: str) -> str:
    import segno

    data_uri: str = segno.make(url, error="m").svg_data_uri(scale=6, border=2)
    return data_uri
