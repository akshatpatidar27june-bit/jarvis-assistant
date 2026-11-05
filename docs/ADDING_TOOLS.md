# Adding a tool

A tool is a `ToolSpec` (see `src/shilex/tools/spec.py`). The model calls it by
`model_name`; the executor validates input, applies policy and confirmation,
tracks a task, enforces the timeout and audits the call.

## 1. Define input and handler

```python
# src/shilex/tools/builtin/notes.py
from pydantic import BaseModel, Field
from shilex.safety.risk import Permission, RiskLevel
from shilex.tools.context import ToolContext
from shilex.tools.spec import ToolResult, ToolSpec


class CreateNoteArgs(BaseModel):
    title: str = Field(min_length=1, max_length=120, description="Short note title.")
    body: str = Field(default="", max_length=10_000, description="Note text.")


async def _create(args: CreateNoteArgs, ctx: ToolContext) -> ToolResult:
    with ctx.reporter.step("Create note"):
        ...  # do the work through ctx.platform or an injected service
    return ToolResult.success(f"Saved “{args.title}”.", title=args.title)


def note_tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            id="notes.create",
            model_name="create_note",
            display_name="Create note",
            description="Save a short note for the user. Use when they ask to note something down.",
            input_model=CreateNoteArgs,
            handler=_create,
            risk=RiskLevel.LOCAL_CHANGE,
            permissions=frozenset(),
            timeout_s=10,
        )
    ]
```

## 2. Choose the risk honestly

| If the tool… | Risk |
|---|---|
| only reads | `READ_ONLY` |
| changes something local and reversible | `LOCAL_CHANGE` |
| sends or publishes anything, or writes to someone's calendar | `EXTERNAL_COMMS` |
| deletes, quits, shuts down, or can lose data | `DESTRUCTIVE` |
| spends or moves money | `FINANCIAL` |

`EXTERNAL_COMMS` and above **must** define `preview(args) -> ConfirmationPreview`
(validated at construction). If the input is fuzzy (a name, a contact),
implement `prepare(args, ctx)` to resolve it to an exact target first and
return a `ToolResult.failure("ambiguous", …, candidates=[…])` when unsure —
the user must approve exactly what will run.

## 3. Report progress

Use `with ctx.reporter.step("…"):` for each user-meaningful step,
`ctx.reporter.note("…")` for detail, and `planned_steps=(…)` on the spec to
show upcoming steps as pending.

## 4. Errors

Raise a `ShilexError` subclass with a `user_message`, or return
`ToolResult.failure(code, message)`. Never leak internals or secrets in
messages. Use the codes `ambiguous`, `not_found`, `needs_clarification` when
the model should ask the user.

## 5. Register and test

Add the specs to `builtin_tools()` (or register at runtime via
`ToolRegistry.register`). Test through the executor with the fakes in
`tests/fakes/` — see `tests/unit/test_builtin_tools.py`.

Rules: no trigger phrases, no direct UI calls, no global state, keep each
module under 400 lines.
