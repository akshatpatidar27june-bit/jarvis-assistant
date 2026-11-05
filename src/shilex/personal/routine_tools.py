"""routine_run / routines_list / routine_save / routine_delete."""

from __future__ import annotations

from pydantic import BaseModel, Field

from shilex.personal.routines import MAX_STEPS, RoutineStore
from shilex.safety.risk import RiskLevel
from shilex.tools.context import ToolContext
from shilex.tools.spec import ToolResult, ToolSpec


class NameArgs(BaseModel):
    name: str = Field(min_length=1, max_length=80, description="Routine name or its phrase.")


class NoArgs(BaseModel):
    pass


class SaveArgs(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    steps: list[str] = Field(
        min_length=1,
        max_length=MAX_STEPS,
        description="Plain-language steps in order, e.g. 'Set volume to 20%', 'Quit WhatsApp'.",
    )
    phrases: list[str] = Field(
        default_factory=list, max_length=6, description="What the user says to start it."
    )


def routine_tools(store: RoutineStore) -> list[ToolSpec]:
    async def run(args: NameArgs, ctx: ToolContext) -> ToolResult:
        routine = await store.find(args.name)
        if routine is None:
            names = ", ".join(r.name for r in await store.all()) or "none yet"
            return ToolResult.failure(
                "not_found", f"No routine called '{args.name}'. Routines: {names}."
            )
        ctx.reporter.note(routine.name)
        return ToolResult.success(
            f"Run the “{routine.name}” routine now: do these steps in order, one at a time, with "
            "your tools. Keep each spoken part short and report what actually happened (e.g. "
            "'nothing was playing'). If a step needs approval, wait for it; if a step can't be "
            "done, say so briefly and continue.",
            steps=list(routine.steps),
        )

    async def list_all(args: NoArgs, ctx: ToolContext) -> ToolResult:
        routines = [r.to_dict() for r in await store.all()]
        return ToolResult.success(f"{len(routines)} routine(s).", routines=routines)

    async def save(args: SaveArgs, ctx: ToolContext) -> ToolResult:
        try:
            routine = await store.save(args.name, args.steps, args.phrases)
        except ValueError as exc:
            return ToolResult.failure("needs_clarification", str(exc))
        return ToolResult.success(
            f"Saved the “{routine.name}” routine with {len(routine.steps)} steps. Start it by "
            + " or ".join(f"saying “{p}”" for p in routine.phrases[:2])
            + "."
        )

    async def delete(args: NameArgs, ctx: ToolContext) -> ToolResult:
        routine = await store.find(args.name)
        if routine is None:
            return ToolResult.failure("not_found", f"No routine called '{args.name}'.")
        await store.delete(routine.id)
        return ToolResult.success(f"Deleted the “{routine.name}” routine.")

    return [
        ToolSpec(
            id="routines.run", model_name="routine_run", display_name="Run routine",
            description="Start one of the user's routines when they say its name or phrase "
            "(e.g. 'good morning Jarvis'). Returns the steps to carry out.",
            input_model=NameArgs, handler=run, risk=RiskLevel.READ_ONLY, timeout_s=10,
        ),
        ToolSpec(
            id="routines.list", model_name="routines_list", display_name="List routines",
            description="List the user's routines with their phrases and steps.",
            input_model=NoArgs, handler=list_all, risk=RiskLevel.READ_ONLY, timeout_s=10,
        ),
        ToolSpec(
            id="routines.save", model_name="routine_save", display_name="Save routine",
            description="Create or change a routine (name, steps, start phrases) when the user "
            "asks. Confirm the steps with the user before saving.",
            input_model=SaveArgs, handler=save, risk=RiskLevel.LOCAL_CHANGE, timeout_s=10,
        ),
        ToolSpec(
            id="routines.delete", model_name="routine_delete", display_name="Delete routine",
            description="Delete a routine the user names.",
            input_model=NameArgs, handler=delete, risk=RiskLevel.LOCAL_CHANGE, timeout_s=10,
        ),
    ]  # fmt: skip
