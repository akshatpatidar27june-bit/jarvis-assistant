"""Choose between the WhatsApp desktop app and WhatsApp Web.

Desktop app first when it is installed and Accessibility is granted; Web
otherwise. A fallback to Web happens only for ``WhatsAppNotSent`` (nothing
could have been sent), so a message is never sent twice.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from enum import StrEnum
from typing import Protocol

from shilex.integrations.whatsapp.desktop_mac import WhatsAppNotSent
from shilex.integrations.whatsapp.web import (
    SendReceipt,
    WhatsAppDriver,
    WhatsAppError,
    WhatsAppState,
)

log = logging.getLogger(__name__)

NEEDS_ACCESSIBILITY = (
    "Not sent: the app needs Accessibility permission to use the WhatsApp app. Open System "
    "Settings → Privacy & Security → Accessibility and turn it on. If it already looks on "
    "(an older copy of the app), remove it with − and turn it on again."
)


class Channel(StrEnum):
    DESKTOP = "desktop"
    WEB = "web"


class DesktopDriver(WhatsAppDriver, Protocol):
    def installed(self) -> bool: ...
    def permitted(self, prompt: bool = False) -> bool: ...
    def usable(self) -> bool: ...


class WhatsAppRouter:
    def __init__(
        self, web: WhatsAppDriver, desktop: DesktopDriver | None, web_linked: Callable[[], bool]
    ) -> None:
        self.web = web
        self.desktop = desktop
        self._web_linked = web_linked

    @property
    def state(self) -> WhatsAppState:
        if self.desktop is not None and self.desktop.usable():
            return WhatsAppState.READY
        return self.web.state

    def channel(self) -> Channel:
        return (
            Channel.DESKTOP if self.desktop is not None and self.desktop.usable() else Channel.WEB
        )

    async def open(self) -> WhatsAppState:
        if self.channel() is Channel.DESKTOP:
            assert self.desktop is not None
            return await self.desktop.open()
        return await self.web.open()

    async def wait_for_login(self, timeout_s: float) -> bool:
        return await self.web.wait_for_login(timeout_s)

    async def send(self, phone_digits: str, text: str) -> SendReceipt:
        desktop = self.desktop
        blocked = desktop is not None and desktop.installed() and not desktop.permitted()
        if desktop is not None and blocked and not self._web_linked():
            # The real blocker is the permission, not WhatsApp Web: say so, and let
            # macOS show its own "allow" prompt for this build of the app.
            desktop.permitted(prompt=True)
            raise WhatsAppError("accessibility", user_message=NEEDS_ACCESSIBILITY)
        if self.channel() is Channel.DESKTOP:
            assert self.desktop is not None
            try:
                return await self.desktop.send(phone_digits, text)
            except WhatsAppNotSent as exc:
                if not self._web_linked():
                    raise
                log.warning("desktop WhatsApp not ready (%s); using WhatsApp Web", exc)
        return await self.web.send(phone_digits, text)

    async def close(self) -> None:
        await self.web.close()

    async def unlink(self) -> None:
        await self.web.unlink()


def desktop_driver() -> DesktopDriver | None:
    """The WhatsApp desktop app driver for this operating system, if there is one."""
    import sys

    if sys.platform == "darwin":
        from shilex.integrations.whatsapp.desktop_mac import WhatsAppDesktopMac

        return WhatsAppDesktopMac()
    if sys.platform == "win32":
        from shilex.integrations.whatsapp.desktop_windows import WhatsAppDesktopWindows

        return WhatsAppDesktopWindows()
    return None
