"""Between the voice session and the tools: screen goals go to computer_task, "stop" stops.

The realtime model often answers a multi-step screen request with a single
ui_inspect and then stops. So when the user's own words ask for a screen task
(agent/intent.py, decided locally) and the model reaches for a single screen tool,
the whole request runs as one computer_task instead, with the user's words as the
goal. Only calls from the voice session pass through here; the agent's own steps
go straight to the executor, so policy and approvals apply to every step as before.

A computer_task runs in the background: the model gets "started" at once (so it
can say it's on it); a step waiting for approval and the result arrive later as app
notices. No step-by-step progress: users found the running commentary tiring.
That matters because the realtime model cancels a pending tool call whenever the
user speaks again, which used to kill a task that takes a minute.

A spoken stop is handled here too, without waiting for the model: running tools
and pending approvals are cancelled, and every tool call is refused until the user
asks for something new (so a late "continue" from the model can't resume work).
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from typing import Protocol

from shilex.agent.intent import is_screen_task, is_stop
from shilex.ai.events import TranscriptUpdated, UserNotice
from shilex.ai.instructions import NOTICE_PREFIX
from shilex.core.events import Event, EventBus
from shilex.safety.confirmation import ConfirmationRequested
from shilex.safety.risk import OriginKind
from shilex.tools.executor import Completed, Outcome, ToolCall, ToolExecutor
from shilex.tools.spec import ToolResult

log = logging.getLogger(__name__)

TASK_TOOL = "computer_task"
# Single screen steps the model may pick for a request that needs several.
SCREEN_STEPS = frozenset({
    "ui_inspect", "ui_click", "ui_type", "ui_key", "ui_scroll", "screen_click",
    "open_application",
})  # fmt: skip
STOPPED = ToolResult.failure(
    "stopped",
    "The user said stop: everything was stopped. Don't continue or retry; wait for "
    "their next instruction.",
)
BUSY = ToolResult.failure(
    "busy",
    "computer_task is already doing this on the screen. Don't act on the screen "
    "yourself; wait for its result.",
)
ALREADY = ToolResult.failure(
    "busy",
    "A screen task is already running; its result will arrive as an app notice. Wait "
    "for it (the user can say stop).",
)
STARTED = ToolResult.success(
    "STARTED, NOT FINISHED: working on it on the screen now. Tell the user in a few words "
    "that you're on it, then stay quiet. Approvals and the result arrive as app notices; "
    "until then don't call computer_task again or act on the screen, don't describe "
    "steps, and don't say it's done.",
    status="started",
)


class Interruptible(Protocol):
    async def interrupt(self) -> None: ...
    async def notify_model(self, notice: str) -> None: ...


class ScreenRouter:
    """Wraps the executor for the voice session (same ``execute`` / ``cancel_background``)."""

    def __init__(
        self,
        executor: ToolExecutor,
        bus: EventBus,
        cancel_tasks: Callable[[str], None],
        need_name: Callable[[], bool] = lambda: False,
    ) -> None:
        self._executor = executor
        self._bus = bus
        self._cancel_tasks = cancel_tasks
        self._need_name = need_name  # music playing: a stop must say the assistant's name
        self.session: Interruptible | None = None
        self._utterance = ""  # the user's latest request, in their words
        self._turn = ""  # the latest finished user turn
        self._stop_turn = ""
        self._routed_turn = ""  # the turn already handed to computer_task
        self._job: asyncio.Task[None] | None = None  # the computer_task in the background
        self._notes: set[asyncio.Task[None]] = set()  # notices on their way to the model
        self._halted = False
        self._waiting_goal = ""  # computer_task asked the user something; keep its goal
        self._stopping: Awaitable[None] | None = None
        bus.subscribe(self._on_transcript, types={TranscriptUpdated.event_type})
        bus.subscribe(self._on_approval, types={ConfirmationRequested.event_type})

    @property
    def working(self) -> bool:
        """A computer_task is running (the mic stays on, so "stop" can be heard)."""
        return self._job is not None and not self._job.done()

    # -- what the user said ------------------------------------------------------

    def _on_transcript(self, event: Event) -> None:
        payload = event.payload
        assert isinstance(payload, TranscriptUpdated)
        if payload.role != "user" or not payload.text.strip():
            return
        if is_stop(payload.text, self._need_name()):
            # Acts on the first words heard, before the sentence (or the model) finishes.
            if not (self._halted and payload.turn_id == self._stop_turn):
                self._stop_turn = payload.turn_id
                self.stop()
            return
        if payload.final:
            # Something new (or "stop…" turned out to be "stop the music"): work may resume.
            self._halted = False
            self._turn, self._utterance = payload.turn_id, payload.text

    def stop(self) -> None:
        """Stop everything now (the event loop's thread)."""
        log.info("voice stop: cancelling running work")
        self._halted = True
        self._waiting_goal = ""
        self._cancel_job()
        self._cancel_tasks("Stopped by voice")
        self._bus.publish(UserNotice(level="info", message="Stopped.", code="voice_stop"))
        if self.session is not None:
            try:
                loop = asyncio.get_running_loop()
            except RuntimeError:
                return
            self._stopping = loop.create_task(self._stop_session(self.session))

    @staticmethod
    async def _stop_session(session: Interruptible) -> None:
        await session.interrupt()  # silences the reply, cancels tools and approvals
        await session.notify_model(
            "[App notice] The user said stop. Everything was stopped. Say only that you "
            "stopped, and don't resume the task."
        )

    # -- tool calls from the voice session -------------------------------------------

    def _route(self, call: ToolCall) -> ToolCall | ToolResult:
        if self._halted:
            return STOPPED
        is_task = call.name == TASK_TOOL
        if self.working and (is_task or call.name in SCREEN_STEPS):
            return ALREADY if is_task else BUSY
        if not is_task and not (
            call.name in SCREEN_STEPS
            and self._turn != self._routed_turn
            and (self._waiting_goal or is_screen_task(self._utterance))
        ):
            return call
        goal = self._waiting_goal or (str(call.args.get("goal", "")) if is_task else "")
        goal = goal or self._utterance
        context = str(call.args.get("context", "")) if is_task else ""
        if self._waiting_goal:  # the user's answer to the agent's question
            context = f"{context} {self._utterance}".strip()
            self._waiting_goal = ""
        self._routed_turn = self._turn
        if not is_task:
            log.info("screen task: %s → computer_task", call.name)
        args = {"goal": goal[:500], **({"context": context[:1000]} if context else {})}
        return ToolCall(TASK_TOOL, args, call.call_id, call.correlation_id, call.origin)

    async def execute(self, call: ToolCall) -> Outcome:
        routed = self._route(call)
        if isinstance(routed, ToolResult):
            return Completed(routed)
        if routed.name != TASK_TOOL:
            return await self._executor.execute(routed)
        self._job = asyncio.get_running_loop().create_task(self._run_job(routed))
        return Completed(STARTED)

    async def _run_job(self, call: ToolCall) -> None:
        try:
            outcome = await self._executor.execute(call)
            result = outcome.result if isinstance(outcome, Completed) else await outcome.outcome
        except asyncio.CancelledError:
            return  # stopped: the stop already told the model
        except Exception:
            log.exception("screen task crashed")
            result = ToolResult.failure("internal_error", "The screen task failed.")
        if self._halted:
            return
        if result.data.get("status") == "needs_user":
            self._waiting_goal = str(call.args["goal"])
        await self._tell(
            f"{NOTICE_PREFIX} Screen task result: {result.message} Tell the user what "
            "happened, saying only what this result says."
        )

    def _say(self, notice: str) -> None:
        note = asyncio.get_running_loop().create_task(self._tell(notice))
        self._notes.add(note)
        note.add_done_callback(self._notes.discard)

    async def _tell(self, notice: str) -> None:
        if self.session is not None:
            await self.session.notify_model(notice)

    def _on_approval(self, event: Event) -> None:
        """A step of the running task waits for approval: the model must ask the user
        out loud (the request isn't one of its own calls, so it would never know)."""
        payload = event.payload
        assert isinstance(payload, ConfirmationRequested)
        if not self.working:
            return
        request = payload.request
        fields = "; ".join(f"{f.label}: {f.value}" for f in request.preview.fields)[:300]
        how = (
            "Ask the user now, in a few words, to say yes or no (or click Approve)."
            if OriginKind.VOICE in request.allowed_origins
            else "Ask the user to click Approve or Cancel on the screen (voice can't approve "
            "this one)."
        )
        self._say(
            f"{NOTICE_PREFIX} The screen task is waiting for the user's approval: "
            f"“{request.preview.title}” ({fields}). {how} It isn't done until they approve."
        )

    def _cancel_job(self) -> None:
        if self._job is not None and not self._job.done():
            self._job.cancel()

    def cancel_background(self) -> None:
        """The Stop button (session.interrupt) stops the screen task too."""
        self._cancel_job()
        self._executor.cancel_background()
