"""open_application and quit_application."""

from __future__ import annotations

from typing import cast

from pydantic import BaseModel, Field

from shilex.platform.app_matching import MatchKind, match_app
from shilex.platform.base import PlatformServices
from shilex.safety.confirmation import ConfirmationPreview, PreviewField
from shilex.safety.risk import Permission, RiskLevel
from shilex.tools.context import ToolContext
from shilex.tools.spec import ToolResult, ToolSpec


class AppNameArgs(BaseModel):
    name: str = Field(
        min_length=1,
        max_length=120,
        description="Application name as the user said it, e.g. 'Chrome', 'Premiere Pro'.",
    )


class ResolvedQuit(BaseModel):
    """Frozen, exact target shown in the confirmation and used for quitting."""

    name: str
    identifier: str
    pid: int


def _platform(ctx: ToolContext) -> PlatformServices:
    return cast(PlatformServices, ctx.platform)


def _clarify(kind: MatchKind, query: str, names: list[str]) -> ToolResult:
    if kind is MatchKind.AMBIGUOUS:
        return ToolResult.failure(
            "ambiguous",
            f"Several apps match '{query}'. Ask the user which one.",
            candidates=names,
        )
    hint = f" Closest: {', '.join(names)}." if names else ""
    return ToolResult.failure("not_found", f"No application matching '{query}'.{hint}")


async def _open(args: AppNameArgs, ctx: ToolContext) -> ToolResult:
    platform = _platform(ctx)
    with ctx.reporter.step("Find application"):
        result = match_app(args.name, await platform.apps.installed())
        if result.kind is MatchKind.NOT_FOUND:
            # The app may have been installed since we indexed; refresh once.
            await platform.apps.refresh()
            result = match_app(args.name, await platform.apps.installed())
        if result.best is None:
            return _clarify(result.kind, args.name, [c.name for c in result.candidates])
        app = result.best
        ctx.reporter.note(app.name)
    with ctx.reporter.step(f"Open {app.name}"):
        await platform.app_control.launch(app)
    return ToolResult.success(f"Opened {app.name}.", app=app.name)


async def _prepare_quit(args: AppNameArgs, ctx: ToolContext) -> ResolvedQuit | ToolResult:
    with ctx.reporter.step("Find running application"):
        running = await _platform(ctx).app_control.running()
        result = match_app(args.name, running)
        if result.best is None:
            if result.kind is MatchKind.NOT_FOUND:
                return ToolResult.failure("not_found", f"'{args.name}' isn't running.")
            return _clarify(result.kind, args.name, [c.name for c in result.candidates])
        app = result.best
        ctx.reporter.note(app.name)
    return ResolvedQuit(name=app.name, identifier=app.identifier, pid=app.pid)


def _quit_preview(target: BaseModel) -> ConfirmationPreview:
    if not isinstance(target, ResolvedQuit):  # before prepare (never shown to the user)
        return ConfirmationPreview(title="Quit application")
    return ConfirmationPreview(
        title=f"Quit {target.name}",
        summary=f"{target.name} will be asked to quit.",
        fields=(PreviewField(label="Application", value=target.name),),
        warning="Unsaved work in this app may be lost.",
    )


async def _quit(target: ResolvedQuit, ctx: ToolContext) -> ToolResult:
    from shilex.platform.base import RunningApp

    with ctx.reporter.step(f"Quit {target.name}"):
        ok = await _platform(ctx).app_control.quit(
            RunningApp(target.name, target.identifier, target.pid)
        )
    if not ok:
        return ToolResult.failure("quit_refused", f"{target.name} didn't quit.")
    return ToolResult.success(f"Asked {target.name} to quit.", app=target.name)


def app_tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            id="system.open_application",
            model_name="open_application",
            display_name="Open application",
            description=(
                "Open (launch or bring forward) an installed desktop application by name. "
                "Use for requests like 'Chrome kholo', 'open Premiere Pro'. If the result "
                "is 'ambiguous', ask the user which candidate they meant."
            ),
            input_model=AppNameArgs,
            handler=_open,
            risk=RiskLevel.LOCAL_CHANGE,
            permissions=frozenset({Permission.APPS_LAUNCH}),
            timeout_s=20,
        ),
        ToolSpec(
            id="system.quit_application",
            model_name="quit_application",
            display_name="Quit application",
            description=(
                "Quit a running application. The user must confirm first (saying yes "
                "works); after calling, tell the user you are waiting for their confirmation."
            ),
            input_model=AppNameArgs,
            handler=_quit,
            prepare=_prepare_quit,
            preview=_quit_preview,
            # Asks first, and yes by voice is enough: quitting is polite (the app itself
            # asks to save unsaved work), so it isn't a destructive, click-only action.
            risk=RiskLevel.EXTERNAL_COMMS,
            permissions=frozenset({Permission.APPS_QUIT}),
            timeout_s=15,
        ),
    ]
