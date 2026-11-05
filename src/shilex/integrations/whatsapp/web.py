"""WhatsApp Web driven through Playwright in a dedicated Chrome profile.

There is no official API for personal WhatsApp accounts, so this automates
the web client the user links once by scanning a QR code. It is
intentionally narrow: open a chat *by phone number* and send one approved
message, then verify it appeared. Page structure changes over time; all
selectors live in ``Selectors`` so they can be updated in one place.
"""

from __future__ import annotations

import asyncio
import logging
import shutil
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import quote

from shilex.core.errors import ShilexError

log = logging.getLogger(__name__)

WEB_URL = "https://web.whatsapp.com/"


class Selectors:
    CHAT_LIST = "#pane-side"
    QR = 'div[data-ref] canvas, canvas[aria-label*="QR" i], canvas[aria-label*="scan" i]'
    COMPOSER = (
        'footer div[contenteditable="true"][role="textbox"], footer div[contenteditable="true"]'
    )
    SEND = 'button[aria-label="Send"], span[data-icon="send"], span[data-icon="wds-ic-send-filled"]'
    INVALID = "text=/phone number shared via url is invalid/i"
    OUTGOING = "div.message-out"
    PENDING = 'span[data-icon="msg-time"]'
    DELIVERED = 'span[data-icon="msg-check"], span[data-icon="msg-dblcheck"]'


class WhatsAppState(StrEnum):
    CLOSED = "closed"
    LOADING = "loading"
    NEEDS_LOGIN = "needs_login"
    READY = "ready"


class WhatsAppError(ShilexError):
    code = "whatsapp"


@dataclass(frozen=True)
class SendReceipt:
    verified: bool
    detail: str


class WhatsAppDriver(Protocol):
    @property
    def state(self) -> WhatsAppState: ...

    async def open(self) -> WhatsAppState: ...
    async def wait_for_login(self, timeout_s: float) -> bool: ...
    async def send(self, phone_digits: str, text: str) -> SendReceipt: ...
    async def close(self) -> None: ...
    async def unlink(self) -> None: ...


def phone_digits(value: str, default_country_code: str = "91") -> str | None:
    """Normalise a phone number to international digits (no '+'), or None."""
    raw = value.strip()
    digits = "".join(ch for ch in raw if ch.isdigit())
    if raw.startswith("+") or raw.startswith("00"):
        digits = digits[2:] if raw.startswith("00") else digits
    elif len(digits) == 10:
        digits = default_country_code + digits
    elif len(digits) == 11 and digits.startswith("0"):
        digits = default_country_code + digits[1:]
    return digits if 8 <= len(digits) <= 15 else None


class WhatsAppWeb:
    def __init__(self, profile_dir: Path, channel: str | None = "chrome") -> None:
        self._profile_dir = profile_dir
        self._channel = channel
        self._playwright: Any = None
        self._context: Any = None
        self._page: Any = None
        self._lock = asyncio.Lock()
        self.state = WhatsAppState.CLOSED

    async def open(self) -> WhatsAppState:
        if self._page is None or self._page.is_closed():
            await self._launch()
        if not self._page.url.startswith(WEB_URL):
            await self._page.goto(WEB_URL, wait_until="domcontentloaded")
        self.state = await self._detect(timeout_s=45)
        return self.state

    async def wait_for_login(self, timeout_s: float) -> bool:
        if self.state is not WhatsAppState.READY:
            try:
                await self._page.wait_for_selector(Selectors.CHAT_LIST, timeout=timeout_s * 1000)
                self.state = WhatsAppState.READY
            except Exception:
                return False
        return True

    async def send(self, phone_digits: str, text: str) -> SendReceipt:
        async with self._lock:
            if await self.open() is not WhatsAppState.READY:
                raise WhatsAppError(
                    "not linked", user_message="WhatsApp isn't linked. Connect it and scan the QR."
                )
            page = self._page
            await page.goto(f"{WEB_URL}send?phone={phone_digits}&text={quote(text)}")
            composer = await self._wait_composer_or_invalid()
            current = (await composer.inner_text()).strip()
            if text.strip()[:20] not in current:
                await composer.click()
                await page.keyboard.insert_text(text)
            await composer.press("Enter")
            return await self._verify(text)

    async def close(self) -> None:
        context, playwright = self._context, self._playwright
        self._context = self._page = self._playwright = None
        self.state = WhatsAppState.CLOSED
        if context is not None:
            try:
                await context.close()
            except Exception:
                log.debug("whatsapp context close failed")
        if playwright is not None:
            await playwright.stop()

    async def unlink(self) -> None:
        """Forget the linked session on this computer (deletes the browser profile)."""
        await self.close()
        if self._profile_dir.exists():
            await asyncio.to_thread(shutil.rmtree, self._profile_dir, True)

    # -- internals -------------------------------------------------------------

    async def _launch(self) -> None:
        try:
            from playwright.async_api import async_playwright
        except ImportError as exc:  # the packaged Mac app ships without it
            raise WhatsAppError(
                "playwright missing",
                user_message="WhatsApp Web isn't available in this version; use the "
                "WhatsApp desktop app.",
            ) from exc

        self.state = WhatsAppState.LOADING
        self._profile_dir.mkdir(parents=True, exist_ok=True)
        self._playwright = await async_playwright().start()
        try:
            self._context = await self._playwright.chromium.launch_persistent_context(
                str(self._profile_dir),
                channel=self._channel,
                headless=False,
                viewport={"width": 1100, "height": 800},
                args=["--disable-blink-features=AutomationControlled"],
            )
        except Exception as exc:
            await self._playwright.stop()
            self._playwright = None
            self.state = WhatsAppState.CLOSED
            raise WhatsAppError(
                f"launch failed: {type(exc).__name__}",
                user_message="Couldn't start Chrome for WhatsApp. Is Google Chrome installed?",
            ) from exc
        pages = self._context.pages
        self._page = pages[0] if pages else await self._context.new_page()
        self._context.on("close", lambda *_: setattr(self, "state", WhatsAppState.CLOSED))

    async def _detect(self, timeout_s: float) -> WhatsAppState:
        page = self._page
        either = f"{Selectors.CHAT_LIST}, {Selectors.QR}"
        try:
            await page.wait_for_selector(either, timeout=timeout_s * 1000)
        except Exception:
            return WhatsAppState.LOADING
        if await page.locator(Selectors.CHAT_LIST).count():
            return WhatsAppState.READY
        return WhatsAppState.NEEDS_LOGIN

    async def _wait_composer_or_invalid(self) -> Any:
        page = self._page
        for _ in range(60):  # up to ~30 s
            if await page.locator(Selectors.INVALID).count():
                raise WhatsAppError("invalid number", user_message="That number isn't on WhatsApp.")
            composer = page.locator(Selectors.COMPOSER).last
            if await composer.count():
                return composer
            await asyncio.sleep(0.5)
        raise WhatsAppError(
            "chat did not open", user_message="WhatsApp didn't open the chat in time."
        )

    async def _verify(self, text: str) -> SendReceipt:
        page = self._page
        snippet = text.strip().splitlines()[0][:40]
        bubble = page.locator(Selectors.OUTGOING).filter(has_text=snippet).last
        for _ in range(40):  # up to ~20 s
            if await bubble.count():
                if await bubble.locator(Selectors.DELIVERED).count():
                    return SendReceipt(True, "Sent ✓")
                if not await bubble.locator(Selectors.PENDING).count():
                    return SendReceipt(True, "Sent")
            await asyncio.sleep(0.5)
        if await bubble.count():
            return SendReceipt(False, "Still sending — check your connection.")
        return SendReceipt(False, "The message didn't appear in the chat.")
