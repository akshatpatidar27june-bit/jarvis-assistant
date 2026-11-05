"""Conversation orchestration: provider events <-> tools <-> audio <-> UI events.

One ``ConversationSession`` lives for the whole app run; ``run_once`` is one
connection (the supervisor calls it again after drops). All methods run on the
core event loop.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from typing import Protocol

from shilex.ai.events import Activity, ConnectionStateChanged, ConnState, ConversationActivity
from shilex.ai.instructions import NOTICE_PREFIX
from shilex.ai.provider import (
    AudioOut,
    InputTranscript,
    Interrupted,
    OutputTranscript,
    ProviderDisconnected,
    ProviderEvent,
    RealtimeProvider,
    ResumeHandleUpdated,
    SessionConfig,
    SessionEnding,
    ToolCallCancelled,
    ToolCallRequested,
    TurnComplete,
)
from shilex.ai.transcript import TranscriptAccumulator
from shilex.ai.wake_gate import WakeGate
from shilex.core.events import EventBus
from shilex.safety.confirmation import ConfirmationService
from shilex.tools.executor import Completed, Deferred, ToolCall, ToolRunner
from shilex.tools.spec import ToolResult

log = logging.getLogger(__name__)

DEGRADED_AFTER_S = 12.0
STALLED_AFTER_S = 30.0
AUDIO_CONNECT_WAIT_S = 8.0
UNHEARD_RESET_S = 8.0
# Gemini Live closes a session that receives nothing for ~150 s (1008 "operation was
# aborted", 2026-10-12). A tenth of a second of silence every 25 s keeps it open.
KEEPALIVE_S = 25.0
# Resume handles expire on Google's side (~2 h). After a long idle disconnect,
# start a fresh session instead of failing with "session expired" (2026-10-12).
RESUME_MAX_AGE_S = 90 * 60.0
KEEPALIVE_PCM = b"\x00\x00" * 1600  # 100 ms of 16 kHz 16-bit mono silence
NOT_ADDRESSED = ToolResult.failure(
    "not_addressed",
    "Ignored: media is playing and the user didn't say your name, so this was probably "
    "lyrics or a video. Do nothing and stay silent.",
)


class AudioOutput(Protocol):
    def play(self, pcm: bytes, sample_rate: int) -> None: ...
    def flush(self) -> None: ...


class ConversationSession:
    def __init__(
        self,
        *,
        provider: RealtimeProvider,
        executor: ToolRunner,
        confirmations: ConfirmationService,
        bus: EventBus,
        build_config: Callable[[], SessionConfig],
        audio_out: AudioOutput | None = None,
        tools_revision: Callable[[], int] = lambda: 0,
        wake_gate: WakeGate | None = None,
    ) -> None:
        self._provider = provider
        self._executor = executor
        self._confirmations = confirmations
        self._bus = bus
        self._build_config = build_config
        self._audio_out = audio_out
        self._tools_revision = tools_revision
        self._transcript = TranscriptAccumulator(bus)
        self._gate = wake_gate or WakeGate(lambda: False, lambda: 0.0)

        self._connected = False
        self._connected_event = asyncio.Event()
        self._resume_handle: str | None = None
        self._handle_at = 0.0
        self._going_away = False
        self._config_revision = -1
        self._awaiting_since: float | None = None
        self._quiet_since: float | None = None
        self._degraded = False
        self._speaking = False
        self._drop_audio_until_turn_end = False
        self._inflight: dict[str, asyncio.Task[None]] = {}
        self._call_confirmations: dict[str, str] = {}
        self._pending_notices: list[str] = []
        self._last_input = 0.0

    @property
    def connected(self) -> bool:
        return self._connected

    # -- connection (called by the supervisor) ------------------------------

    async def run_once(self, on_connected: Callable[[], None]) -> None:
        config = self._build_config()
        self._config_revision = self._tools_revision()
        self._going_away = False
        now = asyncio.get_running_loop().time()
        if self._resume_handle and now - self._handle_at > RESUME_MAX_AGE_S:
            log.info("resume handle too old; starting a fresh session")
            self._resume_handle = None
        try:
            await self._run(config, on_connected)
        except Exception as exc:
            if "expired" in str(exc).lower() and self._resume_handle:
                log.info("previous session expired; the next attempt starts fresh")
                self._resume_handle = None
            raise

    async def _run(self, config: SessionConfig, on_connected: Callable[[], None]) -> None:
        await self._provider.connect(config, self._resume_handle)
        self._connected = True
        on_connected()
        await self._flush_notices()
        self._connected_event.set()
        try:
            pump = asyncio.get_running_loop().create_task(self._pump(), name="ai-pump")
            try:
                await self._watch(pump)
            finally:
                pump.cancel()
                await asyncio.gather(pump, return_exceptions=True)
        finally:
            self._connected = False
            self._connected_event.clear()
            self._awaiting_since = None
            self._transcript.finish_all()
            self._set_speaking(False)
            await self._provider.disconnect()

    async def _pump(self) -> None:
        async for event in self._provider.events():
            await self._handle(event)
            if self._going_away:
                return
        raise ProviderDisconnected("server closed the connection")

    async def _watch(self, pump: asyncio.Task[None]) -> None:
        loop = asyncio.get_running_loop()
        self._last_input = loop.time()
        while not pump.done():
            await asyncio.wait({pump}, timeout=1.0)
            if pump.done():
                continue
            if self._connected and loop.time() - self._last_input > KEEPALIVE_S:
                self._last_input = loop.time()
                try:
                    await self._provider.send_audio(KEEPALIVE_PCM)
                except Exception:
                    log.debug("keep-alive send failed", exc_info=True)
            if self._quiet_since is not None and loop.time() - self._quiet_since > UNHEARD_RESET_S:
                # Nothing was heard as speech: quietly leave "thinking".
                self._quiet_since = None
                self._bus.publish(ConversationActivity(activity=Activity.ASSISTANT_DONE))
            if self._awaiting_since is None:
                if self._config_revision != self._tools_revision() and not (
                    self._speaking or self._inflight
                ):  # tools or voice changed while idle: renew now, not after the next reply
                    log.info("session settings changed; renewing session")
                    self._going_away = True
                    return
                continue
            waited = loop.time() - self._awaiting_since
            if waited > STALLED_AFTER_S:
                raise ProviderDisconnected(
                    "no response from model",
                    user_message="The AI stopped responding.",
                )
            if waited > DEGRADED_AFTER_S and not self._degraded:
                self._degraded = True
                self._bus.publish(
                    ConnectionStateChanged(
                        service="ai", state=ConnState.DEGRADED, detail="Waiting for the AI…"
                    )
                )
        pump.result()  # re-raise pump errors

    # -- user input ---------------------------------------------------------

    async def send_text(self, text: str) -> bool:
        text = text.strip()
        if not text:
            return False
        if not self._connected:
            return False
        self._transcript.add_complete("user", text)
        self._last_input = asyncio.get_running_loop().time()
        self._gate.open_turn()
        self.mark_user_turn_ended(expect_reply=True)
        await self._provider.send_text(text)
        return True

    async def send_audio(self, pcm: bytes) -> None:
        # Speech captured while (re)connecting is held briefly, not dropped.
        if await self._wait_connected():
            self._last_input = asyncio.get_running_loop().time()
            await self._provider.send_audio(pcm)

    async def send_video_frame(self, jpeg: bytes) -> bool:
        if not self._connected:
            return False
        self._last_input = asyncio.get_running_loop().time()
        await self._provider.send_video_frame(jpeg)
        return True

    async def end_audio_stream(self) -> None:
        if await self._wait_connected():
            await self._provider.end_audio_stream()

    async def _wait_connected(self) -> bool:
        if self._connected:
            return True
        try:
            async with asyncio.timeout(AUDIO_CONNECT_WAIT_S):
                await self._connected_event.wait()
        except TimeoutError:
            return False
        return self._connected

    def mark_user_turn_ended(self, expect_reply: bool = False) -> None:
        """Local VAD saw speech end. Only a stall if the model actually heard
        something (``expect_reply``, or an input transcript arrives): background
        noise legitimately gets no answer and must not force a reconnect."""
        now = asyncio.get_running_loop().time()
        if expect_reply:
            self._awaiting_since = now
        else:
            self._quiet_since = now
        self._bus.publish(ConversationActivity(activity=Activity.USER_TURN_ENDED))

    async def interrupt(self) -> None:
        """Stop button: silence the assistant and cancel in-flight work."""
        if self._audio_out is not None:
            self._audio_out.flush()
        self._drop_audio_until_turn_end = self._speaking
        self._set_speaking(False)
        for task in list(self._inflight.values()):
            task.cancel()
        self._confirmations.cancel_all("stopped by user")
        self._executor.cancel_background()
        self._awaiting_since = None
        self._bus.publish(ConversationActivity(activity=Activity.INTERRUPTED))

    # -- provider events ----------------------------------------------------

    async def _handle(self, event: ProviderEvent) -> None:
        if not isinstance(event, InputTranscript | ResumeHandleUpdated | SessionEnding):
            self._response_arrived()
        match event:
            case AudioOut(pcm=pcm, sample_rate=rate):
                if self._drop_audio_until_turn_end:
                    return
                if not self._gate.allows():
                    self._gate.hold_audio(pcm, rate)
                    return
                self._play(pcm, rate)
            case InputTranscript(text=text):
                self._transcript.append("user", text)
                if self._gate.hear(text):
                    self._release_held()
                # The model heard real speech: now a missing reply is a stall.
                self._awaiting_since = asyncio.get_running_loop().time()
                self._quiet_since = None
            case OutputTranscript(text=text):
                if self._drop_audio_until_turn_end:
                    return
                if not self._gate.allows():
                    self._gate.hold_text(text)
                    return
                if NOTICE_PREFIX in text:  # only the app may write these; don't show it
                    log.warning("model imitated an app notice: %s", text[:120])
                    text = text.replace(NOTICE_PREFIX, "").strip()
                self._transcript.finish("user")
                self._transcript.append("assistant", text)
            case ToolCallRequested() as call:
                self._transcript.finish("user")
                self._start_tool(call)
            case ToolCallCancelled(call_ids=ids):
                self._cancel_tools(ids)
            case Interrupted():
                log.info("model reply interrupted by speech (was speaking: %s)", self._speaking)
                if self._audio_out is not None:
                    self._audio_out.flush()
                self._transcript.finish("assistant")
                self._set_speaking(False)
                self._bus.publish(ConversationActivity(activity=Activity.INTERRUPTED))
                await self._flush_notices()
            case TurnComplete():
                if self._gate.end_turn():
                    log.info("music playing and not addressed by name; reply dropped")
                self._drop_audio_until_turn_end = False
                self._transcript.finish_all()
                self._speaking = False
                self._bus.publish(ConversationActivity(activity=Activity.ASSISTANT_DONE))
                await self._flush_notices()  # app notices that came while it was speaking
                if self._tools_revision() != self._config_revision:
                    log.info("tool set changed; renewing session")
                    self._going_away = True
            case SessionEnding(time_left_s=left):
                log.info("server going away (%.1fs left)", left or 0)
                self._going_away = True
            case ResumeHandleUpdated(handle=handle):
                self._resume_handle = handle
                self._handle_at = asyncio.get_running_loop().time()

    def _play(self, pcm: bytes, rate: int) -> None:
        self._transcript.finish("user")
        self._set_speaking(True)
        if self._audio_out is not None:
            self._audio_out.play(pcm, rate)

    def _release_held(self) -> None:
        audio, text = self._gate.release()
        if text:
            self._transcript.finish("user")
            self._transcript.append("assistant", "".join(text))
        for pcm, rate in audio:
            self._play(pcm, rate)

    def _response_arrived(self) -> None:
        self._awaiting_since = None
        self._quiet_since = None
        if self._degraded:
            self._degraded = False
            self._bus.publish(ConnectionStateChanged(service="ai", state=ConnState.CONNECTED))

    def _set_speaking(self, speaking: bool) -> None:
        if speaking == self._speaking:
            return
        self._speaking = speaking
        activity = Activity.ASSISTANT_SPEAKING if speaking else Activity.ASSISTANT_DONE
        self._bus.publish(ConversationActivity(activity=activity))

    # -- tools ------------------------------------------------------------------

    def _start_tool(self, call: ToolCallRequested) -> None:
        task = asyncio.get_running_loop().create_task(self._run_tool(call))
        self._inflight[call.call_id] = task
        task.add_done_callback(lambda _t: self._inflight.pop(call.call_id, None))

    def _cancel_tools(self, ids: tuple[str, ...]) -> None:
        for call_id in ids:
            task = self._inflight.get(call_id)
            if task is not None:
                task.cancel()
            confirmation_id = self._call_confirmations.pop(call_id, None)
            if confirmation_id is not None:
                self._confirmations.cancel(confirmation_id, "cancelled by the model")

    async def _run_tool(self, call: ToolCallRequested) -> None:
        if not await self._gate.wait_addressed():
            log.info("music playing and not addressed by name; ignoring %s", call.name)
            await self._reply_tool(call, NOT_ADDRESSED)
            return
        outcome = await self._executor.execute(
            ToolCall(name=call.name, args=dict(call.args), call_id=call.call_id)
        )
        if isinstance(outcome, Completed):
            await self._reply_tool(call, outcome.result)
            return
        assert isinstance(outcome, Deferred)
        self._call_confirmations[call.call_id] = outcome.confirmation_id
        await self._reply_tool(call, outcome.interim_result())
        final = await outcome.outcome
        self._call_confirmations.pop(call.call_id, None)
        await self.notify_model(f"{NOTICE_PREFIX} '{outcome.summary}': {final.message}")

    async def _reply_tool(self, call: ToolCallRequested, result: ToolResult) -> None:
        if not self._connected:
            log.info("dropping result for %s: session closed", call.name)
            return
        self._awaiting_since = asyncio.get_running_loop().time()
        await self._provider.send_tool_result(call.call_id, call.name, result.for_model())

    async def notify_model(self, notice: str) -> None:
        self._gate.open_turn()
        if self._connected and not self._speaking:  # never cut a reply off mid-sentence
            await self._provider.send_text(notice)
        else:
            self._pending_notices.append(notice)

    async def _flush_notices(self) -> None:
        notices, self._pending_notices = self._pending_notices, []
        for notice in notices:
            await self._provider.send_text(notice)
