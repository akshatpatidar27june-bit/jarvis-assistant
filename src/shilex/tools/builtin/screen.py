"""screen_share / screen_stop tools (the model asks; the user approves)."""

from __future__ import annotations

import asyncio
from enum import StrEnum
from typing import TYPE_CHECKING, cast

from pydantic import BaseModel, Field

from shilex.safety.confirmation import ConfirmationPreview, PreviewField
from shilex.safety.risk import Permission, RiskLevel
from shilex.tools.context import ToolContext
from shilex.tools.spec import ToolResult, ToolSpec

if TYPE_CHECKING:
    from shilex.app.live_screen import LiveScreen


AFTER_CLICK_LOOK_S = 1.2


class Mode(StrEnum):
    ONCE = "once"
    LIVE = "live"


class ShareArgs(BaseModel):
    mode: Mode = Field(
        default=Mode.ONCE,
        description="'once' = a single snapshot (e.g. 'ye error kya hai?'); 'live' = keep "
        "watching while the user works ('mera screen dekhte raho').",
    )


class NoArgs(BaseModel):
    pass


class PointArgs(BaseModel):
    x: int = Field(
        ge=0, le=1000, description="Horizontal position in the latest screen image, 0-1000."
    )
    y: int = Field(
        ge=0, le=1000, description="Vertical position in the latest screen image, 0-1000."
    )
    what: str = Field(
        min_length=1, max_length=80, description="What you are clicking, e.g. 'Skip ad button'."
    )


class PlannedPoint(BaseModel):
    screen_x: float
    screen_y: float
    what: str
    found_label: str = ""  # what Accessibility says is at that spot ('' if unknown)
    app: str = ""  # the app in front, for "Always allow in <app>"


def screen_tools(live: LiveScreen) -> list[ToolSpec]:
    from shilex.app.live_screen import LiveScreenError
    from shilex.platform.base import PlatformServices
    from shilex.tools.builtin.ui_targets import label_risk

    async def prepare_point(args: PointArgs, ctx: ToolContext) -> PlannedPoint | ToolResult:
        ui = cast(PlatformServices, ctx.platform).ui
        if ui is None:
            return ToolResult.failure("screen_unavailable", "Clicking isn't available here.")
        try:
            sx, sy = await live.point_on_screen(args.x, args.y)
        except LiveScreenError as exc:
            return ToolResult.failure("needs_clarification", exc.user_message)
        found = await asyncio.to_thread(ui.element_at, sx, sy)
        label = found[1] if found else ""
        target = await asyncio.to_thread(ui.target_app)
        app = target.name if target is not None else ""
        return PlannedPoint(screen_x=sx, screen_y=sy, what=args.what, found_label=label, app=app)

    def point_risk(plan: BaseModel) -> RiskLevel:
        if not isinstance(plan, PlannedPoint):
            return RiskLevel.EXTERNAL_COMMS
        if plan.found_label:
            # Judge by what is really there, and by what the model says it is.
            return max(label_risk(plan.found_label), label_risk(plan.what))
        return max(RiskLevel.EXTERNAL_COMMS, label_risk(plan.what))  # unknown spot: ask

    def point_preview(plan: BaseModel) -> ConfirmationPreview:
        if not isinstance(plan, PlannedPoint):
            return ConfirmationPreview(title="Click on the screen")
        fields = [PreviewField(label="Target", value=plan.what)]
        if plan.found_label:
            fields.append(PreviewField(label="Control there", value=plan.found_label))
        return ConfirmationPreview(
            title=f"Click {plan.what}",
            fields=tuple(fields),
            warning=None if plan.found_label else "This spot couldn't be identified exactly.",
        )

    async def click_point(plan: PlannedPoint, ctx: ToolContext) -> ToolResult:
        ui = cast(PlatformServices, ctx.platform).ui
        assert ui is not None
        with ctx.reporter.step(f"Click {plan.what}"):
            await asyncio.to_thread(ui.click_at, plan.screen_x, plan.screen_y)
        with ctx.reporter.step("Check result"):
            await asyncio.sleep(AFTER_CLICK_LOOK_S)
            try:
                await live.look_once()
            except LiveScreenError:
                return ToolResult.success(
                    f"Clicked {plan.what}, but couldn't look again. Ask the user if it worked."
                )
        return ToolResult.success(
            f"Clicked {plan.what}. A fresh snapshot was just sent: check it shows the expected "
            "result before telling the user it worked; if not, say so."
        )

    def preview(args: BaseModel) -> ConfirmationPreview:
        live_mode = isinstance(args, ShareArgs) and args.mode is Mode.LIVE
        return ConfirmationPreview(
            title="Share your screen live" if live_mode else "Show your screen once",
            fields=(
                PreviewField(
                    label="What",
                    value="Changed frames while you talk (auto-off when idle)"
                    if live_mode
                    else "One snapshot of the current screen",
                ),
            ),
            warning="What's visible is sent to Google Gemini. Close anything private first.",
        )

    def risk_for(_: BaseModel) -> RiskLevel:
        # Asking again within a few minutes of the user's approval is just friction.
        return RiskLevel.LOCAL_CHANGE if live.has_consent() else RiskLevel.EXTERNAL_COMMS

    async def share(args: ShareArgs, ctx: ToolContext) -> ToolResult:
        live.grant_consent()  # only reached after approval or within an active consent window
        try:
            if args.mode is Mode.ONCE:
                with ctx.reporter.step("Capture screen"):
                    await live.look_once()
                return ToolResult.success(
                    "Sent one snapshot of the user's screen. Describe what you see and answer."
                )
            with ctx.reporter.step("Start Live Screen"):
                await live.start()
            return ToolResult.success(
                "Live Screen is on: you now receive the user's screen as it changes. "
                "It turns off by itself when the conversation goes quiet."
            )
        except LiveScreenError as exc:
            return ToolResult.failure("screen_unavailable", exc.user_message)

    async def stop(_: NoArgs, ctx: ToolContext) -> ToolResult:
        await live.stop()
        return ToolResult.success("Live Screen is off.")

    return [
        ToolSpec(
            id="screen.share",
            model_name="screen_share",
            display_name="Share screen",
            description="See the user's screen when they ask you to look at it ('mera screen "
            "dekho', 'ye error kya hai'). Prefer mode 'once' unless they want you to keep "
            "watching. Needs the user's approval.",
            input_model=ShareArgs,
            handler=share,
            preview=preview,
            risk=RiskLevel.LOCAL_CHANGE,
            risk_for=risk_for,
            permissions=frozenset({Permission.NETWORK}),
            timeout_s=20,
        ),
        ToolSpec(
            id="screen.click",
            model_name="screen_click",
            display_name="Click on screen",
            description="Click a spot you can SEE in the latest screen image, using 0-1000 "
            "coordinates on that image. Use when ui_click can't find a control by name (e.g. "
            "a 'Skip ad' button in a web player). The screen must not have changed since you "
            "looked; risky or unidentifiable targets need the user's approval.",
            input_model=PointArgs,
            handler=click_point,
            prepare=prepare_point,
            preview=point_preview,
            risk=RiskLevel.LOCAL_CHANGE,
            risk_for=point_risk,
            allow_scope=lambda plan: plan.app if isinstance(plan, PlannedPoint) else "",
            permissions=frozenset({Permission.ACCESSIBILITY}),
            timeout_s=20,
        ),
        ToolSpec(
            id="screen.stop",
            model_name="screen_stop",
            display_name="Stop sharing screen",
            description="Stop Live Screen when the user asks or the task is finished.",
            input_model=NoArgs,
            handler=stop,
            risk=RiskLevel.LOCAL_CHANGE,
            timeout_s=5,
        ),
    ]
