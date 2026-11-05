"""To-do tools: add, list, update (complete/reschedule/wait/rename), delete."""

from __future__ import annotations

from datetime import date
from enum import StrEnum

from pydantic import BaseModel, Field

from shilex.personal.todos import Status, TodoList, View
from shilex.safety.confirmation import ConfirmationPreview, PreviewField
from shilex.safety.risk import RiskLevel
from shilex.tools.context import ToolContext
from shilex.tools.spec import ToolResult, ToolSpec

DUE_HELP = "ISO date like '2026-10-07' (resolve 'kal', 'Friday' with get_current_datetime)."


class AddArgs(BaseModel):
    title: str = Field(
        min_length=1, max_length=200, description="Short task, e.g. 'Update thumbnail'."
    )
    due: str | None = Field(default=None, description=f"Optional due date. {DUE_HELP}")
    notes: str = Field(default="", max_length=2000)


class ListArgs(BaseModel):
    view: View = Field(default=View.OPEN, description="Which tasks to show.")


class Action(StrEnum):
    COMPLETE = "complete"
    REOPEN = "reopen"
    RESCHEDULE = "reschedule"
    WAIT = "wait"
    RENAME = "rename"


class UpdateArgs(BaseModel):
    task: str = Field(min_length=1, max_length=200, description="Task id or words from its title.")
    action: Action
    due: str | None = Field(default=None, description=f"For reschedule. {DUE_HELP} Null clears it.")
    new_title: str | None = Field(default=None, max_length=200)
    waiting_on: str | None = Field(
        default=None, max_length=200, description="Who/what it waits on."
    )


class TaskRef(BaseModel):
    task: str = Field(min_length=1, max_length=200, description="Task id or words from its title.")


class Resolved(BaseModel):
    todo_id: str
    title: str
    action: Action | None = None
    due: str | None = None
    new_title: str | None = None
    waiting_on: str | None = None


def _parse_due(text: str | None) -> date | None:
    return date.fromisoformat(text.strip()[:10]) if text else None


def todo_tools(todos: TodoList) -> list[ToolSpec]:
    async def resolve(query: str) -> Resolved | ToolResult:
        exact = await todos.get(query)
        if exact is not None:
            return Resolved(todo_id=exact.id, title=exact.title)
        matches = await todos.find(query)
        if not matches:
            return ToolResult.failure("not_found", f"No open task matches '{query}'.")
        if len(matches) > 1:
            return ToolResult.failure(
                "ambiguous",
                f"Several tasks match '{query}'. Ask which one.",
                candidates=[m.title for m in matches[:6]],
            )
        return Resolved(todo_id=matches[0].id, title=matches[0].title)

    async def add(args: AddArgs, ctx: ToolContext) -> ToolResult:
        try:
            due = _parse_due(args.due)
        except ValueError:
            return ToolResult.failure("needs_clarification", f"Which day? {DUE_HELP}")
        with ctx.reporter.step("Add task"):
            todo = await todos.add(args.title.strip(), due, args.notes)
        when = f" for {due.strftime('%a')} {due.day} {due.strftime('%b')}" if due else ""
        return ToolResult.success(f"Added “{todo.title}”{when}.", task=todo.to_dict(todos.today()))

    async def list_tasks(args: ListArgs, ctx: ToolContext) -> ToolResult:
        items = await todos.in_view(args.view)
        today = todos.today()
        return ToolResult.success(f"{len(items)} task(s).", tasks=[t.to_dict(today) for t in items])

    async def prepare_update(args: UpdateArgs, ctx: ToolContext) -> Resolved | ToolResult:
        with ctx.reporter.step("Find task"):
            found = await resolve(args.task)
        if isinstance(found, ToolResult):
            return found
        if args.action is Action.RESCHEDULE:
            try:
                _parse_due(args.due)
            except ValueError:
                return ToolResult.failure("needs_clarification", f"Which day? {DUE_HELP}")
        if args.action is Action.RENAME and not (args.new_title or "").strip():
            return ToolResult.failure("needs_clarification", "What should the new title be?")
        return found.model_copy(
            update={
                "action": args.action,
                "due": args.due,
                "new_title": args.new_title,
                "waiting_on": args.waiting_on,
            }
        )

    async def update(r: Resolved, ctx: ToolContext) -> ToolResult:
        with ctx.reporter.step("Update task"):
            if r.action is Action.COMPLETE:
                todo = await todos.update(r.todo_id, status=Status.COMPLETED)
                msg = f"Marked “{r.title}” done."
            elif r.action is Action.REOPEN:
                todo = await todos.update(r.todo_id, status=Status.OPEN)
                msg = f"Reopened “{r.title}”."
            elif r.action is Action.RESCHEDULE:
                due = _parse_due(r.due)
                todo = await todos.update(r.todo_id, due=due, status=Status.OPEN)
                msg = f"Moved “{r.title}” to {due.isoformat() if due else 'no date'}."
            elif r.action is Action.WAIT:
                todo = await todos.update(
                    r.todo_id, status=Status.WAITING, waiting_on=r.waiting_on or ""
                )
                msg = f"“{r.title}” is now waiting" + (
                    f" on {r.waiting_on}." if r.waiting_on else "."
                )
            else:
                todo = await todos.update(r.todo_id, title=(r.new_title or "").strip())
                msg = f"Renamed to “{(r.new_title or '').strip()}”."
        if todo is None:
            return ToolResult.failure("not_found", "That task no longer exists.")
        return ToolResult.success(msg, task=todo.to_dict(todos.today()))

    async def prepare_delete(args: TaskRef, ctx: ToolContext) -> Resolved | ToolResult:
        return await resolve(args.task)

    def preview(r: BaseModel) -> ConfirmationPreview:
        title = r.title if isinstance(r, Resolved) else "task"
        return ConfirmationPreview(
            title=f"Delete task “{title}”", fields=(PreviewField(label="Task", value=title),)
        )

    async def delete(r: Resolved, ctx: ToolContext) -> ToolResult:
        with ctx.reporter.step("Delete task"):
            await todos.delete(r.todo_id)
        return ToolResult.success(f"Deleted “{r.title}”.")

    return [
        ToolSpec(
            id="todos.add",
            model_name="tasks_add",
            display_name="Add task",
            description="Add a personal to-do (not a calendar event), e.g. 'thumbnail update "
            "karna yaad rakhna'. Use calendar_create instead when it has a specific time.",
            input_model=AddArgs,
            handler=add,
            risk=RiskLevel.LOCAL_CHANGE,
            timeout_s=10,
        ),
        ToolSpec(
            id="todos.list",
            model_name="tasks_list",
            display_name="Check tasks",
            description="List personal tasks: inbox (no date), today (incl. overdue), upcoming, "
            "waiting, completed, or all_open.",
            input_model=ListArgs,
            handler=list_tasks,
            risk=RiskLevel.READ_ONLY,
            timeout_s=10,
        ),
        ToolSpec(
            id="todos.update",
            model_name="tasks_update",
            display_name="Update task",
            description="Complete, reopen, reschedule ('ye task kal shift karo'), mark waiting, "
            "or rename a task.",
            input_model=UpdateArgs,
            handler=update,
            prepare=prepare_update,
            risk=RiskLevel.LOCAL_CHANGE,
            timeout_s=10,
        ),
        ToolSpec(
            id="todos.delete",
            model_name="tasks_delete",
            display_name="Delete task",
            description="Delete a task permanently. Prefer completing it. The user must click "
            "to approve.",
            input_model=TaskRef,
            handler=delete,
            prepare=prepare_delete,
            preview=preview,
            risk=RiskLevel.DESTRUCTIVE,
            timeout_s=10,
        ),
    ]
