"""WhatsApp connection card.

Desktop app (macOS) when installed: needs Accessibility permission once.
Otherwise WhatsApp Web: link once by QR; unlink deletes the local profile.
"""

from __future__ import annotations

import asyncio
import subprocess

from shilex.core.errors import ShilexError
from shilex.integrations.base import ConnectorState, ConnectorStatus, TestOutcome
from shilex.integrations.whatsapp.router import Channel, WhatsAppRouter
from shilex.integrations.whatsapp.web import WhatsAppState
from shilex.storage.repositories import MetaStore

LINKED_KEY = "whatsapp.linked"
LOGIN_TIMEOUT_S = 180
ACCESSIBILITY_PANE = "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility"


class WhatsAppConnector:
    id = "whatsapp"

    def __init__(self, router: WhatsAppRouter, meta: MetaStore) -> None:
        self._router = router
        self._meta = meta

    @property
    def linked(self) -> bool:
        return self._meta.get_sync(LINKED_KEY) == "1"

    def _desktop_installed(self) -> bool:
        return self._router.desktop is not None and self._router.desktop.installed()

    def status(self) -> ConnectorStatus:
        kind = "qr"
        if self._desktop_installed():
            kind = "accessibility"
            if self._router.channel() is Channel.DESKTOP:
                state, detail = ConnectorState.CONNECTED, "Using the WhatsApp app"
            else:
                state = ConnectorState.NEEDS_ATTENTION
                detail = "Allow Accessibility so JARVIS can use the WhatsApp app"
        elif self._router.web.state is WhatsAppState.NEEDS_LOGIN:
            state, detail = (
                ConnectorState.NEEDS_ATTENTION,
                "Scan the QR code in the WhatsApp window",
            )
        elif self.linked:
            state, detail = ConnectorState.CONNECTED, "WhatsApp Web linked"
        else:
            state, detail = ConnectorState.DISCONNECTED, "Link once by scanning a QR code"
        return ConnectorStatus(
            id=self.id,
            name="WhatsApp",
            description="Send approved messages",
            state=state,
            detail=detail,
            can_connect=state is not ConnectorState.CONNECTED or kind == "qr",
            can_disconnect=kind == "qr" and self.linked,
            can_test=state is ConnectorState.CONNECTED,
            connect_kind=kind,
        )

    async def connect(self, secret: str | None = None) -> TestOutcome:
        if self._desktop_installed():
            desktop = self._router.desktop
            assert desktop is not None
            if desktop.permitted(prompt=True):
                return TestOutcome(True, "Ready to use the WhatsApp app.")
            await asyncio.to_thread(subprocess.run, ["open", ACCESSIBILITY_PANE], check=False)
            return TestOutcome(
                False,
                "In System Settings → Accessibility, turn on the app you run JARVIS from "
                "(Terminal for now), then press Test.",
            )
        try:
            state = await self._router.web.open()
            if state is WhatsAppState.LOADING:
                return TestOutcome(False, "WhatsApp Web didn't load. Check your connection.")
            if state is WhatsAppState.NEEDS_LOGIN and not await self._router.web.wait_for_login(
                LOGIN_TIMEOUT_S
            ):
                return TestOutcome(False, "QR code wasn't scanned in time. Try again.")
        except ShilexError as exc:
            return TestOutcome(False, exc.user_message)
        self._meta.set_sync(LINKED_KEY, "1")
        return TestOutcome(True, "WhatsApp Web linked.")

    async def disconnect(self) -> None:
        await self._router.web.unlink()
        self._meta.set_sync(LINKED_KEY, "0")

    async def test(self) -> TestOutcome:
        if self._router.channel() is Channel.DESKTOP:
            await self._router.open()
            return TestOutcome(True, "WhatsApp app is ready.")
        try:
            state = await self._router.web.open()
        except ShilexError as exc:
            return TestOutcome(False, exc.user_message)
        if state is WhatsAppState.READY:
            return TestOutcome(True, "WhatsApp Web is ready.")
        if state is WhatsAppState.NEEDS_LOGIN:
            self._meta.set_sync(LINKED_KEY, "0")
            return TestOutcome(False, "Logged out — reconnect and scan the QR code.")
        return TestOutcome(False, "WhatsApp Web didn't load.")
