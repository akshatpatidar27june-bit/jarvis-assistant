"""computer_task: carry out a multi-step goal on the screen, step by step, verified.

Loop: observe (accessible controls of the app in front; a screenshot only when that
isn't enough) → ask the planner for one action → run it through the *normal* tools
(ui_click, ui_type, open_application… via the executor, so policy and approvals
apply unchanged) → observe again. The planner never approves anything and never
calls tools directly; it only proposes.

Stops on: the user's stop (the task is cancelled), a declined approval, the same
step proposed three times, too many planner errors, or the step / time limits.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from pydantic import BaseModel, Field

from shilex.agent.planner import SYSTEM, PlannerReplyError, Step, build_prompt, parse_reply
from shilex.core.errors import ShilexError
from shilex.safety.risk import Permission, RiskLevel
from shilex.tools.builtin.clipboard import looks_secret
from shilex.tools.context import ToolContext
from shilex.tools.executor import Completed, Deferred, ToolCall
from shilex.tools.spec import ToolResult, ToolSpec

log = logging.getLogger(__name__)

MAX_STEPS = 25
MAX_ACTIVE_S = 300  # time spent working (waiting for the user's approval doesn't count)
SETTLE_S = 0.8  # let the interface update before looking again
SPARSE_CONTROLS = 8  # fewer readable controls than this: take a screenshot too
MAX_REPEATS = 3
MAX_BAD_REPLIES = 3
FORMAT_REMINDER = (
    "\n\nYour previous reply had no valid JSON object. Reply with exactly ONE JSON object "
    "and nothing else."
)
SENT_CHECK = (
    '\n\nYou SENT “{text}” earlier. Before "done", check that the input box no longer '
    "holds it and that a reply NEWER than your message is visible after it. An answer that "
    "was already on the screen before you sent doesn't count: wait and look again."
)
SCREEN_TEXT_CHARS = 2500  # the newest text on screen, e.g. a chat reply
# Sites that are also desktop apps: the installed app is used first (the user's own,
# signed-in app), the website only when it isn't installed.
APP_SITES = {
    "chatgpt.com": "ChatGPT", "chat.openai.com": "ChatGPT", "claude.ai": "Claude",
    "web.whatsapp.com": "WhatsApp", "open.spotify.com": "Spotify",
    "gemini.google.com": "Gemini", "perplexity.ai": "Perplexity", "notion.so": "Notion",
    "slack.com": "Slack", "discord.com": "Discord", "web.telegram.org": "Telegram",
}  # fmt: skip


class TaskArgs(BaseModel):
    goal: str = Field(min_length=3, max_length=500, description="What to achieve, in full.")
    context: str = Field(
        default="", max_length=1000,
        description="Anything the user already said that helps (e.g. their answer to a "
        "question this tool asked earlier).",
    )  # fmt: skip


def _to_call(step: Step) -> ToolCall:
    a = step.args
    match step.action:
        case "click":
            return ToolCall("ui_click", {"target": str(a["target"])})
        case "type":
            args: dict[str, Any] = {"text": str(a["text"]), "submit": bool(a.get("submit"))}
            if a.get("target"):
                args["target"] = str(a["target"])
            return ToolCall("ui_type", args)
        case "key":
            return ToolCall("ui_key", {"combo": str(a["combo"])})
        case "scroll":
            direction = "up" if str(a.get("direction", "down")) == "up" else "down"
            pages = min(max(int(a.get("pages", 1) or 1), 1), 10)
            return ToolCall("ui_scroll", {"direction": direction, "pages": pages})
        case "open_app":
            return ToolCall("open_application", {"name": str(a["name"])})
        case "open_url":
            return ToolCall("open_url", {"url": str(a["url"])})
        case "click_point":
            what = str(a.get("what") or "the spot")[:80]
            return ToolCall("screen_click", {"x": int(a["x"]), "y": int(a["y"]), "what": what})
    raise ValueError(step.action)


def app_for_url(url: str) -> str | None:
    """The desktop app for a site that has one ("https://chatgpt.com/…" → "ChatGPT")."""
    from urllib.parse import urlsplit

    host = (urlsplit(url if "//" in url else f"https://{url}").hostname or "").lower()
    host = host.removeprefix("www.")
    return next((app for site, app in APP_SITES.items() if host == site), None)


def _is_enter(combo: str) -> bool:
    return combo.replace(" ", "").lower() in ("return", "enter", "cmd+return", "cmd+enter")


def _cancelled(ctx: ToolContext) -> bool:
    state = getattr(ctx.reporter, "state", None)
    return bool(getattr(state, "finished", False))


class ComputerAgent:
    def __init__(self, router: Any, screen: Any) -> None:
        self._router = router
        self._screen = screen  # LiveScreen: look_for_agent()

    async def _run_tool(self, ctx: ToolContext, call: ToolCall) -> ToolResult:
        assert ctx.run_tool is not None
        outcome = await ctx.run_tool(call)
        if isinstance(outcome, Deferred):
            with ctx.reporter.step("Waiting for your approval"):
                return await outcome.outcome
        assert isinstance(outcome, Completed)
        return outcome.result

    async def _observe(self, ctx: ToolContext) -> tuple[str, list[str], str, str]:
        result = await self._run_tool(ctx, ToolCall("ui_inspect", {}))
        if not result.ok:
            return "", [], f"Couldn't read the screen's controls: {result.message}", ""
        elements = result.data.get("elements") or []
        controls = [f"{e['ref']} {e['role']} '{e['label']}'" for e in elements]
        text = await self._run_tool(ctx, ToolCall("ui_read", {"last_chars": SCREEN_TEXT_CHARS}))
        screen_text = text.message.split("\n", 1)[1] if text.ok and "\n" in text.message else ""
        return str(result.data.get("app", "")), controls, "", screen_text

    async def _act(self, ctx: ToolContext, step: Step) -> ToolResult:
        app = app_for_url(str(step.args.get("url", ""))) if step.action == "open_url" else None
        if app is not None:
            opened = await self._run_tool(ctx, ToolCall("open_application", {"name": app}))
            if opened.ok:
                return opened  # the user's own app, already signed in
        return await self._run_tool(ctx, _to_call(step))

    async def _look(self) -> tuple[bytes | None, str]:
        try:
            frame = await self._screen.look_for_agent()
        except ShilexError as exc:
            return None, f"(No screenshot: {exc.user_message})"
        return frame.jpeg, "A screenshot of the screen is attached (x,y 0-1000 for click_point)."

    async def run(self, goal: str, context: str, ctx: ToolContext) -> ToolResult:
        if ctx.run_tool is None:
            return ToolResult.failure("unavailable", "Computer control isn't available here.")
        history: list[str] = []
        repeats: dict[str, int] = {}
        bad_replies = 0
        reminder = ""  # after an unusable reply: ask again, firmly, for the format
        typed = sent = ""  # the last text typed, and the last one sent (Enter)
        want_look = True  # the first step always gets a picture of where things stand
        active, started = 0.0, time.monotonic()
        for number in range(1, MAX_STEPS + 1):
            if _cancelled(ctx):
                return ToolResult.failure("cancelled", "Stopped. " + self._progress(history))
            if active > MAX_ACTIVE_S:
                return ToolResult.failure("time_limit", "Took too long. " + self._progress(history))
            step_started = time.monotonic()
            with ctx.reporter.step("Look at the screen"):
                app, controls, note, screen_text = await self._observe(ctx)
                image = None
                if want_look or len(controls) < SPARSE_CONTROLS:
                    image, look_note = await self._look()
                    note = f"{note}\n{look_note}".strip()
            prompt = build_prompt(goal, context, history, app, controls, note, screen_text)
            if sent:
                prompt += SENT_CHECK.format(text=sent[:80])
            prompt, reminder = prompt + reminder, ""
            asked = time.monotonic()
            try:
                reply = await self._router.run(
                    prompt, "computer", web=False, images=(image,) if image else (), system=SYSTEM
                )
                log.info(
                    "planner step %s: %s/%s in %.1fs (%s controls, image: %s)",
                    number, reply.provider, reply.model, time.monotonic() - asked,
                    len(controls), image is not None,
                )  # fmt: skip
            except ShilexError as exc:
                return ToolResult.failure("planner_failed", f"{exc.user_message} "
                                          + self._progress(history))  # fmt: skip
            try:
                step = parse_reply(reply.text)
            except PlannerReplyError as exc:
                bad_replies += 1
                log.info("planner reply unusable (%s): %r", exc, reply.text[:80])
                reminder = FORMAT_REMINDER
                history.append(f"{number}. (planner reply unusable: {exc})")
                if bad_replies >= MAX_BAD_REPLIES:
                    return ToolResult.failure("planner_failed", "The AI kept giving unusable "
                                              "answers. " + self._progress(history))  # fmt: skip
                continue
            want_look = False
            active += time.monotonic() - step_started
            if step.action == "done":
                return ToolResult.success(
                    f"Finished in {number} steps. What the screen showed: {step.args['summary']}",
                    steps=history,
                )
            if step.action == "fail":
                return ToolResult.failure(
                    "stuck", f"{step.args['reason']} " + self._progress(history)
                )
            if step.action == "ask_user":
                return ToolResult.success(
                    f"NEED THE USER: {step.args['question']} (Ask them, then call computer_task "
                    "again with the same goal and their answer as context.)",
                    status="needs_user", steps=history,
                )  # fmt: skip
            if step.action == "look":
                want_look = True
                history.append(f"{number}. looked at the screen")
                continue
            if step.action == "wait":
                seconds = min(max(float(step.args.get("seconds", 2) or 2), 0.5), 10)
                with ctx.reporter.step("Wait for the page"):
                    await asyncio.sleep(seconds)
                history.append(f"{number}. waited {seconds:g}s")
                continue
            if step.action == "type" and looks_secret(str(step.args.get("text", ""))):
                history.append(f"{number}. refused to type something that looks like a secret")
                return ToolResult.failure("refused", "That needs a password or code, which I "
                                          "never type. Please enter it yourself.")  # fmt: skip
            signature = step.signature()
            repeats[signature] = repeats.get(signature, 0) + 1
            if repeats[signature] >= MAX_REPEATS:
                return ToolResult.failure("stuck", "I kept trying the same thing. "
                                          + self._progress(history))  # fmt: skip
            act_started = time.monotonic()
            with ctx.reporter.step(step.describe().capitalize()):
                result = await self._act(ctx, step)
            history.append(
                f"{number}. {step.describe()} → {'ok' if result.ok else 'FAILED'}: "
                f"{result.message[:200]}"
            )
            if (result.error_code or "").startswith("confirmation_"):
                return ToolResult.failure("declined", "You didn't approve that step, so I "
                                          "stopped. " + self._progress(history))  # fmt: skip
            want_look = not result.ok or step.action == "click_point"
            if result.ok and step.action == "type":
                typed = str(step.args.get("text", ""))
                sent = typed if step.args.get("submit") else sent
            elif result.ok and step.action == "key" and _is_enter(str(step.args.get("combo", ""))):
                sent = typed or sent
            await asyncio.sleep(SETTLE_S)
            active += time.monotonic() - act_started
        log.info(
            "computer_task gave up after %s steps (%.0fs)", MAX_STEPS, time.monotonic() - started
        )
        return ToolResult.failure("step_limit", "Too many steps. " + self._progress(history))

    @staticmethod
    def _progress(history: list[str]) -> str:
        if not history:
            return "Nothing was done."
        return "Steps so far: " + " | ".join(history[-6:])


def agent_tools(router: Any, screen: Any) -> list[ToolSpec]:
    agent = ComputerAgent(router, screen)

    async def computer_task(args: TaskArgs, ctx: ToolContext) -> ToolResult:
        return await agent.run(args.goal, args.context, ctx)

    return [
        ToolSpec(
            id="ui.computer_task",
            model_name="computer_task",
            display_name="Do it on the screen",
            description="Carry out a multi-step goal in apps or websites on the user's screen "
            "(e.g. 'open ChatGPT and find my chat about Recordly', 'fill this form with my "
            "name'). Works step by step, checking the screen after each step; risky steps "
            "still ask the user. For a single click or key, use the ui_* tools instead.",
            input_model=TaskArgs,
            handler=computer_task,
            risk=RiskLevel.LOCAL_CHANGE,
            permissions=frozenset({Permission.ACCESSIBILITY}),
            timeout_s=900,
        )
    ]
