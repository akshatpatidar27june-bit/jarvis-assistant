"""Gemini Live implementation of RealtimeProvider (google-genai SDK)."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections.abc import AsyncIterator, Callable
from typing import Any

from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from websockets.exceptions import ConnectionClosed, ConnectionClosedOK

from shilex.ai.provider import (
    HealthReport,
    ProviderAuthError,
    ProviderConfigError,
    ProviderDisconnected,
    ProviderError,
    ProviderEvent,
    ProviderQuotaError,
    SessionConfig,
)
from shilex.ai.providers.gemini_live.mapping import (
    INPUT_MIME,
    build_live_config,
    function_response,
    translate,
)

log = logging.getLogger(__name__)

CONNECT_TIMEOUT_S = 15.0
SEND_TIMEOUT_S = 10.0


class GeminiLiveProvider:
    name = "gemini_live"

    def __init__(self, api_key: Callable[[], str | None]) -> None:
        self._api_key = api_key
        self._stack: contextlib.AsyncExitStack | None = None
        self._session: Any = None

    # -- lifecycle ----------------------------------------------------------

    async def connect(self, config: SessionConfig, resume_handle: str | None = None) -> None:
        await self.disconnect()
        client = self._client()
        live_config = build_live_config(config, resume_handle)
        stack = contextlib.AsyncExitStack()
        try:
            async with asyncio.timeout(CONNECT_TIMEOUT_S):
                self._session = await stack.enter_async_context(
                    client.aio.live.connect(model=config.model, config=live_config)
                )
        except TimeoutError as exc:
            await stack.aclose()
            raise ProviderDisconnected(
                "connect timed out", user_message="Couldn't reach Gemini (timed out)."
            ) from exc
        except BaseException as exc:
            await stack.aclose()
            raise _classify(exc) from exc
        self._stack = stack
        log.info(
            "gemini live connected", extra={"model": config.model, "resumed": bool(resume_handle)}
        )

    async def disconnect(self) -> None:
        stack, self._stack, self._session = self._stack, None, None
        if stack is not None:
            with contextlib.suppress(Exception):
                await stack.aclose()

    # -- sending ------------------------------------------------------------

    async def send_audio(self, pcm: bytes) -> None:
        await self._send(
            lambda s: s.send_realtime_input(audio=types.Blob(data=pcm, mime_type=INPUT_MIME))
        )

    async def end_audio_stream(self) -> None:
        await self._send(lambda s: s.send_realtime_input(audio_stream_end=True))

    async def send_video_frame(self, jpeg: bytes) -> None:
        await self._send(
            lambda s: s.send_realtime_input(video=types.Blob(data=jpeg, mime_type="image/jpeg"))
        )

    async def send_text(self, text: str) -> None:
        await self._send(lambda s: s.send_realtime_input(text=text))

    async def send_tool_result(self, call_id: str, name: str, result: dict[str, Any]) -> None:
        response = function_response(call_id, name, result)
        await self._send(lambda s: s.send_tool_response(function_responses=[response]))

    async def _send(self, op: Callable[[Any], Any]) -> None:
        session = self._session
        if session is None:
            raise ProviderDisconnected("not connected")
        try:
            async with asyncio.timeout(SEND_TIMEOUT_S):
                await op(session)
        except TimeoutError as exc:
            raise ProviderDisconnected("send timed out") from exc
        except Exception as exc:
            raise _classify(exc) from exc

    # -- receiving ----------------------------------------------------------

    async def events(self) -> AsyncIterator[ProviderEvent]:
        session = self._session
        if session is None:
            raise ProviderDisconnected("not connected")
        try:
            while True:
                # receive() yields one model turn, then stops; loop for the next.
                got_any = False
                async for message in session.receive():
                    got_any = True
                    for event in translate(message):
                        yield event
                if not got_any:
                    return
        except ConnectionClosedOK:
            return
        except Exception as exc:
            raise _classify(exc) from exc

    # -- health -------------------------------------------------------------

    async def health_check(self, model: str) -> HealthReport:
        if not self._api_key():
            return HealthReport(False, "No Gemini API key configured", needs_user_action=True)
        started = time.perf_counter()
        try:
            async with asyncio.timeout(20):  # slow connections are common
                info = await self._client().aio.models.get(model=model)
        except TimeoutError:
            return HealthReport(False, "Gemini did not respond (timeout)")
        except Exception as exc:
            err = _classify(exc)
            return HealthReport(False, err.user_message, needs_user_action=not err.retryable)
        latency = int((time.perf_counter() - started) * 1000)
        actions = getattr(info, "supported_actions", None) or []
        if actions and "bidiGenerateContent" not in actions:
            return HealthReport(False, f"{model} does not support live audio", latency, True)
        return HealthReport(True, f"{model} reachable", latency)

    def _client(self) -> genai.Client:
        key = self._api_key()
        if not key:
            raise ProviderAuthError(
                "missing api key", user_message="Add your Gemini API key in Settings → AI."
            )
        return genai.Client(api_key=key)


def _classify(exc: BaseException) -> ProviderError:
    if isinstance(exc, ProviderError):
        return exc
    text = str(exc)
    lowered = text.lower()
    if "quota" in lowered or "resource_exhausted" in lowered or "billing" in lowered:
        return ProviderQuotaError(
            text,
            user_message="Gemini quota exceeded for this key. Turn off Web search in "
            "Settings → AI, or check your plan in Google AI Studio.",
        )
    if isinstance(exc, ConnectionClosed):
        reason = (exc.rcvd.reason if exc.rcvd else "") or ""
        lowered = f"{lowered} {reason.lower()}"
        if "api key" in lowered or "permission" in lowered or "unauthenticated" in lowered:
            return ProviderAuthError(text, user_message="Gemini rejected the API key.")
        if "not found" in lowered or "not supported" in lowered:
            return ProviderConfigError(
                text, user_message="The selected Gemini model isn't available for live audio."
            )
        return ProviderDisconnected(text, user_message="The connection to Gemini dropped.")
    if isinstance(exc, genai_errors.APIError) and not isinstance(
        exc, genai_errors.ClientError | genai_errors.ServerError
    ):
        # Live connect failures arrive as a bare APIError carrying the
        # websocket close code (e.g. 1007 "API key not valid").
        if "api key" in lowered or "unauthenticated" in lowered or "permission" in lowered:
            return ProviderAuthError(text, user_message="Gemini rejected the API key.")
        if "not found" in lowered or "not supported" in lowered:
            return ProviderConfigError(
                text, user_message="The selected Gemini model isn't available for live audio."
            )
        return ProviderDisconnected(text, user_message="The connection to Gemini dropped.")
    if isinstance(exc, genai_errors.ClientError):
        code = getattr(exc, "code", None)
        if code in (401, 403) or "api key" in lowered:
            return ProviderAuthError(text, user_message="Gemini rejected the API key.")
        if code == 404:
            return ProviderConfigError(text, user_message="That Gemini model wasn't found.")
        if code == 429:
            return ProviderDisconnected(text, user_message="Gemini rate limit reached.")
        return ProviderDisconnected(text, user_message="Gemini returned an error.")
    if isinstance(exc, genai_errors.ServerError):
        return ProviderDisconnected(text, user_message="Gemini is having problems.")
    if isinstance(exc, OSError):
        return ProviderDisconnected(text, user_message="No connection to Gemini.")
    return ProviderDisconnected(f"{type(exc).__name__}: {text}")
