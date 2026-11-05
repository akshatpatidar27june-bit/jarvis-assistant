"""Computer control tools: inspect, click, type, key, scroll.

Targets are resolved *before* approval (prepare) and re-found right before
acting, so the user approves exactly which element in which app is used.
Risk rises with what is being touched: "Send", "Delete", "Buy", Enter in a
field, ⌘Q… need approval; destructive/financial ones need a click.
"""

from __future__ import annotations

import asyncio
from enum import StrEnum
from typing import cast

from pydantic import BaseModel, Field

from shilex.platform.base import PlatformServices, TargetApp, UiControl, UiElement
from shilex.safety.confirmation import ConfirmationPreview, PreviewField
from shilex.safety.risk import Permission, RiskLevel
from shilex.tools.builtin.ui_read import ui_read_tools
from shilex.tools.builtin.ui_targets import (
    _REF,
    _TEXT_ROLES,
    find_element,
    key_risk,
    label_risk,
)
from shilex.tools.context import ToolContext
from shilex.tools.spec import ToolResult, ToolSpec


class Action(StrEnum):
    CLICK = "click"
    TYPE = "type"
    KEY = "key"
    SCROLL = "scroll"


class Planned(BaseModel):
    """Frozen, serialisable description of one UI action (what the user approves)."""

    action: Action
    app_pid: int
    app_name: str
    role: str = ""
    label: str = ""
    ordinal: int = 0  # which of several identical role+label elements
    text: str = ""
    submit: bool = False
    combo: str = ""
    lines: int = 0


class InspectArgs(BaseModel):
    query: str = Field(
        default="",
        max_length=80,
        description="Optional words to find specific controls anywhere in the window "
        "(e.g. 'skip', 'save'); empty lists the first controls.",
    )


class ClickArgs(BaseModel):
    target: str = Field(
        min_length=1,
        max_length=120,
        description="Element ref from the latest ui_inspect (e.g. 'e12') or its exact visible "
        "label (e.g. 'Skip ad'). Never CSS/XPath selectors or made-up ids.",
    )
    role: str | None = Field(
        default=None, description="Optional role filter, e.g. 'button', 'link'."
    )


class TypeArgs(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    target: str | None = Field(
        default=None,
        max_length=120,
        description="Field ref/label to type into; empty = focused field.",
    )
    submit: bool = Field(
        default=False,
        description="Press Enter afterwards (sends/submits). Use this instead of a separate "
        "ui_key Enter so the user approves one action, not two.",
    )


class KeyArgs(BaseModel):
    combo: str = Field(
        min_length=1,
        max_length=40,
        description="Shortcut like 'cmd+w', 'cmd+shift+t', 'escape', 'tab', 'down'.",
    )


class Direction(StrEnum):
    UP = "up"
    DOWN = "down"


class ScrollArgs(BaseModel):
    direction: Direction
    pages: int = Field(default=1, ge=1, le=10)


def ui_tools() -> list[ToolSpec]:
    snapshot: dict[int, list[UiElement]] = {}

    def control(ctx: ToolContext) -> UiControl:
        ui = cast(PlatformServices, ctx.platform).ui
        if ui is None:
            raise RuntimeError("no ui control")
        return ui

    async def target_app(ctx: ToolContext) -> TargetApp | ToolResult:
        app = await asyncio.to_thread(control(ctx).target_app)
        if app is None:
            return ToolResult.failure(
                "needs_clarification", "Which app should I act on? Open it first."
            )
        return app

    async def resolve(
        ctx: ToolContext, app: TargetApp, target: str, role: str | None
    ) -> UiElement | ToolResult:
        if _REF.match(target.strip()):
            old = next((e for e in snapshot.get(app.pid, []) if e.ref == target.strip()), None)
            if old is None:
                return ToolResult.failure(
                    "not_found", f"Unknown ref '{target}'. Call ui_inspect again (refs expire)."
                )
            target, role = old.label, old.role
        # Search the whole window for this label (not just the first N controls).
        elements = await asyncio.to_thread(control(ctx).elements, app, target)
        matches, _ = find_element(elements, target, role)
        if not matches:
            return ToolResult.failure(
                "not_found", f"No '{target}' in {app.name}. Use ui_inspect to see what's there."
            )
        if len({(m.role, m.label) for m in matches}) > 1:
            return ToolResult.failure(
                "ambiguous",
                f"Several elements match '{target}' in {app.name}. Ask which one.",
                candidates=[f"{m.ref} {m.role} '{m.label}'" for m in matches[:6]],
            )
        return matches[0]

    def ordinal(elements: list[UiElement], chosen: UiElement) -> int:
        same = [e for e in elements if e.role == chosen.role and e.label == chosen.label]
        return next((i for i, e in enumerate(same) if e.ref == chosen.ref), 0)

    async def locate(ctx: ToolContext, plan: Planned) -> tuple[TargetApp, UiElement] | ToolResult:
        app = TargetApp(plan.app_pid, plan.app_name, "")
        elements = await asyncio.to_thread(control(ctx).elements, app, plan.label)
        same = [e for e in elements if e.role == plan.role and e.label == plan.label]
        if len(same) <= plan.ordinal:
            return ToolResult.failure(
                "not_found", f"'{plan.label}' is no longer on screen in {plan.app_name}."
            )
        return app, same[plan.ordinal]

    # -- prepare (resolve exactly what will be touched) -----------------------------

    async def inspect(args: InspectArgs, ctx: ToolContext) -> ToolResult:
        app = await target_app(ctx)
        if isinstance(app, ToolResult):
            return app
        with ctx.reporter.step(f"Read {app.name} window"):
            elements = await asyncio.to_thread(control(ctx).elements, app, args.query)
        snapshot.clear()
        snapshot[app.pid] = elements
        hint = (
            f" {app.name} shares few readable controls: use computer_task with the user's whole "
            "goal (it can look at the screen and click by sight). Never guess ids."
            if len(elements) < 3 and not args.query
            else ""
        )
        return ToolResult.success(
            f"{len(elements)} controls in {app.name}.{hint}",
            app=app.name,
            elements=[{"ref": e.ref, "role": e.role, "label": e.label} for e in elements],
        )

    async def prepare_click(args: ClickArgs, ctx: ToolContext) -> Planned | ToolResult:
        app = await target_app(ctx)
        if isinstance(app, ToolResult):
            return app
        with ctx.reporter.step(f"Find '{args.target}' in {app.name}"):
            found = await resolve(ctx, app, args.target, args.role)
            if isinstance(found, ToolResult):
                return found
            elements = await asyncio.to_thread(control(ctx).elements, app, found.label)
        return Planned(
            action=Action.CLICK,
            app_pid=app.pid,
            app_name=app.name,
            role=found.role,
            label=found.label,
            ordinal=ordinal(elements, found),
        )

    async def prepare_type(args: TypeArgs, ctx: ToolContext) -> Planned | ToolResult:
        app = await target_app(ctx)
        if isinstance(app, ToolResult):
            return app
        plan = Planned(
            action=Action.TYPE,
            app_pid=app.pid,
            app_name=app.name,
            text=args.text,
            submit=args.submit,
        )
        if args.target:
            found = await resolve(ctx, app, args.target, None)
            if isinstance(found, ToolResult):
                return found
            if found.role not in _TEXT_ROLES:
                return ToolResult.failure(
                    "needs_clarification", f"'{found.label}' isn't a text field."
                )
            elements = await asyncio.to_thread(control(ctx).elements, app, found.label)
            plan = plan.model_copy(
                update={
                    "role": found.role,
                    "label": found.label,
                    "ordinal": ordinal(elements, found),
                }
            )
        return plan

    async def prepare_key(args: KeyArgs, ctx: ToolContext) -> Planned | ToolResult:
        from shilex.platform.macos.ui_control import KEYCODES

        parts = [p.strip().lower() for p in args.combo.replace(" ", "").split("+") if p.strip()]
        if not parts or parts[-1] not in KEYCODES:
            return ToolResult.failure(
                "needs_clarification", f"I don't know the key '{args.combo}'."
            )
        app = await target_app(ctx)
        if isinstance(app, ToolResult):
            return app
        return Planned(action=Action.KEY, app_pid=app.pid, app_name=app.name, combo="+".join(parts))

    async def prepare_scroll(args: ScrollArgs, ctx: ToolContext) -> Planned | ToolResult:
        app = await target_app(ctx)
        if isinstance(app, ToolResult):
            return app
        lines = args.pages if args.direction is Direction.DOWN else -args.pages
        return Planned(action=Action.SCROLL, app_pid=app.pid, app_name=app.name, lines=lines)

    # -- risk + preview ----------------------------------------------------------------

    def app_of(plan: BaseModel) -> str:
        return plan.app_name if isinstance(plan, Planned) else ""

    def risk_for(plan: BaseModel) -> RiskLevel:
        if not isinstance(plan, Planned):
            return RiskLevel.LOCAL_CHANGE
        if plan.action is Action.CLICK:
            return label_risk(plan.label)
        if plan.action is Action.KEY:
            return key_risk(plan.combo)
        if plan.action is Action.TYPE and plan.submit:
            return RiskLevel.EXTERNAL_COMMS
        return RiskLevel.LOCAL_CHANGE

    def preview(plan: BaseModel) -> ConfirmationPreview:
        if not isinstance(plan, Planned):
            return ConfirmationPreview(title="Control the computer")
        where = PreviewField(label="App", value=plan.app_name)
        if plan.action is Action.CLICK:
            return ConfirmationPreview(
                title=f"Click “{plan.label}” in {plan.app_name}",
                fields=(where, PreviewField(label="Control", value=f"{plan.role} “{plan.label}”")),
            )
        if plan.action is Action.TYPE:
            fields = [where, PreviewField(label="Text", value=plan.text)]
            if plan.submit:
                fields.append(PreviewField(label="Then", value="Press Enter (sends / submits)"))
            return ConfirmationPreview(title=f"Type in {plan.app_name}", fields=tuple(fields))
        if plan.action is Action.KEY:
            return ConfirmationPreview(
                title=f"Press {plan.combo} in {plan.app_name}", fields=(where,)
            )
        return ConfirmationPreview(title=f"Scroll in {plan.app_name}", fields=(where,))

    # -- act -------------------------------------------------------------------------------

    async def run(plan: Planned, ctx: ToolContext) -> ToolResult:
        ui = control(ctx)
        app = TargetApp(plan.app_pid, plan.app_name, "")
        with ctx.reporter.step(preview(plan).title):
            if plan.action is Action.CLICK:
                located = await locate(ctx, plan)
                if isinstance(located, ToolResult):
                    return located
                how = await asyncio.to_thread(ui.press, *located)
                return ToolResult.success(f"Clicked “{plan.label}” in {plan.app_name} ({how}).")
            if plan.action is Action.TYPE:
                if plan.label:
                    located = await locate(ctx, plan)
                    if isinstance(located, ToolResult):
                        return located
                    await asyncio.to_thread(ui.focus, located[1])
                await asyncio.to_thread(ui.type_text, app, plan.text)
                if plan.submit:
                    await asyncio.to_thread(ui.key_combo, app, "return")
                return ToolResult.success(f"Typed into {plan.app_name}.")
            if plan.action is Action.KEY:
                await asyncio.to_thread(ui.key_combo, app, plan.combo)
                return ToolResult.success(f"Pressed {plan.combo} in {plan.app_name}.")
            await asyncio.to_thread(ui.scroll, app, plan.lines)
            return ToolResult.success(f"Scrolled in {plan.app_name}.")

    perms = frozenset({Permission.ACCESSIBILITY})
    ui_note = (
        "Acts on the app the user was using (not JARVIS). Use ui_inspect first when "
        "unsure what's on screen. Risky targets need user approval."
    )
    return [
        ToolSpec(
            id="ui.inspect",
            model_name="ui_inspect",
            display_name="Read the window",
            description="List the clickable controls and fields in the user's current app "
            "window, with refs (e1, e2…) to use in ui_click/ui_type.",
            input_model=InspectArgs,
            handler=inspect,
            risk=RiskLevel.READ_ONLY,
            permissions=perms,
            timeout_s=20,
        ),
        ToolSpec(
            id="ui.click",
            model_name="ui_click",
            display_name="Click",
            description=f"Click a button, link, tab, checkbox or menu item. {ui_note}",
            input_model=ClickArgs,
            handler=run,
            prepare=prepare_click,
            preview=preview,
            risk_for=risk_for,
            allow_scope=app_of,
            risk=RiskLevel.LOCAL_CHANGE,
            permissions=perms,
            timeout_s=20,
        ),
        ToolSpec(
            id="ui.type",
            model_name="ui_type",
            display_name="Type",
            description=f"Type text into a field (or the focused field). {ui_note}",
            input_model=TypeArgs,
            handler=run,
            prepare=prepare_type,
            preview=preview,
            risk_for=risk_for,
            allow_scope=app_of,
            risk=RiskLevel.LOCAL_CHANGE,
            permissions=perms,
            timeout_s=20,
        ),
        ToolSpec(
            id="ui.key",
            model_name="ui_key",
            display_name="Press keys",
            description=f"Press a key or shortcut (cmd+w, cmd+t, escape, tab, arrows). {ui_note}",
            input_model=KeyArgs,
            handler=run,
            prepare=prepare_key,
            preview=preview,
            risk_for=risk_for,
            allow_scope=app_of,
            risk=RiskLevel.LOCAL_CHANGE,
            permissions=perms,
            timeout_s=20,
        ),
        ToolSpec(
            id="ui.scroll",
            model_name="ui_scroll",
            display_name="Scroll",
            description=f"Scroll the current app up or down by pages. {ui_note}",
            input_model=ScrollArgs,
            handler=run,
            prepare=prepare_scroll,
            preview=preview,
            risk_for=risk_for,
            risk=RiskLevel.LOCAL_CHANGE,
            permissions=perms,
            timeout_s=20,
        ),
        *ui_read_tools(),
    ]
