"""Gemini connection card: API key in the OS vault + live health test."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable

from shilex.ai.events import ConnState
from shilex.ai.provider import HealthReport
from shilex.credentials.store import CredentialKey, CredentialStore, CredentialStoreError
from shilex.integrations.base import ConnectorState, ConnectorStatus, TestOutcome

log = logging.getLogger(__name__)

KEYCHAIN_REFUSED = (
    "Your computer didn't let me save the key in its password store. Try again and, if it "
    "asks, click “Always Allow” (on a Mac you may need to type your Mac password)."
)


class GeminiConnector:
    id = "gemini"

    def __init__(
        self,
        credentials: CredentialStore,
        health_check: Callable[[], Awaitable[HealthReport]],
        connection_state: Callable[[], ConnState],
        on_key_changed: Callable[[], None],
    ) -> None:
        self._credentials = credentials
        self._health_check = health_check
        self._connection_state = connection_state
        self._on_key_changed = on_key_changed

    def status(self) -> ConnectorStatus:
        has_key = self._credentials.exists(CredentialKey.GEMINI_API_KEY)
        conn = self._connection_state()
        if not has_key:
            state, detail = ConnectorState.DISCONNECTED, "Add your Gemini API key"
        elif conn in (ConnState.CONNECTED, ConnState.RECOVERED):
            state, detail = ConnectorState.CONNECTED, "Live session active"
        elif conn is ConnState.STANDBY:
            state, detail = ConnectorState.CONNECTED, "Key saved · standby"
        else:
            state, detail = ConnectorState.NEEDS_ATTENTION, f"Connection: {conn.value}"
        return ConnectorStatus(
            id=self.id,
            name="Gemini Live",
            description="Realtime voice model",
            state=state,
            detail=detail,
            can_connect=True,
            can_disconnect=has_key,
            can_test=has_key,
            connect_kind="api_key",
        )

    async def connect(self, secret: str | None = None) -> TestOutcome:
        key = (secret or "").strip()
        if len(key) < 20 or any(ch.isspace() for ch in key):
            return TestOutcome(False, "That doesn't look like a Gemini API key.")
        try:
            previous = self._credentials.get(CredentialKey.GEMINI_API_KEY)
            self._credentials.set(CredentialKey.GEMINI_API_KEY, key)
        except CredentialStoreError as exc:
            log.warning("Gemini key not saved: %s", exc)
            return TestOutcome(False, KEYCHAIN_REFUSED)
        report = await self._health_check()
        if report.ok or not report.needs_user_action:
            # Accepted, or Gemini just couldn't be reached (slow internet): keep the key.
            log.info("Gemini key saved (%s)", "checked" if report.ok else "not checked yet")
            self._on_key_changed()
            if report.ok:
                return self._outcome(report)
            return TestOutcome(True, f"Key saved, but I couldn't check it yet: {report.detail} "
                               "I'll connect once the internet is working.")  # fmt: skip
        log.info("Gemini key refused: %s", report.detail)
        try:
            if previous:
                self._credentials.set(CredentialKey.GEMINI_API_KEY, previous)
            else:
                self._credentials.delete(CredentialKey.GEMINI_API_KEY)
        except CredentialStoreError as exc:
            log.warning("couldn't restore the previous Gemini key: %s", exc)
        return self._outcome(report)

    async def disconnect(self) -> None:
        self._credentials.delete(CredentialKey.GEMINI_API_KEY)
        self._on_key_changed()

    async def test(self) -> TestOutcome:
        return self._outcome(await self._health_check())

    @staticmethod
    def _outcome(report: HealthReport) -> TestOutcome:
        detail = report.detail
        if report.latency_ms is not None:
            detail = f"{detail} ({report.latency_ms} ms)"
        return TestOutcome(report.ok, detail)
