"""Memory tools for the model: remember, recall, forget."""

from __future__ import annotations

from pydantic import BaseModel, Field

from shilex.personal.memory import Category, MemoryStore, looks_secret
from shilex.safety.risk import RiskLevel
from shilex.tools.context import ToolContext
from shilex.tools.spec import ToolResult, ToolSpec


class RememberArgs(BaseModel):
    content: str = Field(
        min_length=3,
        max_length=500,
        description="One self-contained fact in third person, e.g. 'User edits videos in the "
        "mornings', 'User prefers short replies'.",
    )
    category: Category = Category.FACT
    pinned: bool = Field(
        default=False,
        description="True only for standing preferences about how to respond or behave.",
    )


class RecallArgs(BaseModel):
    query: str = Field(min_length=1, max_length=200, description="What to look for.")


class ForgetArgs(BaseModel):
    query: str = Field(min_length=1, max_length=200, description="Memory id or what to forget.")


def memory_tools(store: MemoryStore) -> list[ToolSpec]:
    async def remember(args: RememberArgs, ctx: ToolContext) -> ToolResult:
        if looks_secret(args.content):
            return ToolResult.failure(
                "refused", "I don't store passwords, codes, keys or card numbers in memory."
            )
        with ctx.reporter.step("Remember"):
            memory, created = await store.save(args.content, args.category, args.pinned)
        verb = "Remembered" if created else "Updated memory"
        return ToolResult.success(f"{verb}: {memory.content}", id=memory.id)

    async def recall(args: RecallArgs, ctx: ToolContext) -> ToolResult:
        found = await store.search(args.query, limit=6, mark_used=True)
        return ToolResult.success(
            f"{len(found)} related memor{'y' if len(found) == 1 else 'ies'}.",
            memories=[
                {"id": m.id, "content": m.content, "category": m.category.value} for m in found
            ],
        )

    async def forget(args: ForgetArgs, ctx: ToolContext) -> ToolResult:
        target = await store.get(args.query)
        if target is None:
            found = await store.search(args.query, limit=3)
            if not found:
                return ToolResult.failure("not_found", "Nothing like that is remembered.")
            if len(found) > 1:
                return ToolResult.failure(
                    "ambiguous",
                    "Several memories match. Ask which one.",
                    candidates=[m.content for m in found],
                )
            target = found[0]
        with ctx.reporter.step("Forget"):
            await store.delete(target.id)
        return ToolResult.success(f"Forgot: {target.content}")

    return [
        ToolSpec(
            id="memory.remember",
            model_name="memory_remember",
            display_name="Remember",
            description="Save a lasting fact or preference about the user. Only when the user "
            "asks you to remember it, or clearly states a lasting preference about themselves. "
            "Never store passwords, OTPs, card numbers or other secrets. Reminders and to-dos "
            "belong in tasks_add instead; nicknames for people belong in contacts_save aliases.",
            input_model=RememberArgs,
            handler=remember,
            risk=RiskLevel.LOCAL_CHANGE,
            timeout_s=10,
        ),
        ToolSpec(
            id="memory.recall",
            model_name="memory_recall",
            display_name="Recall",
            description="Search what you remember about the user. Use before answering "
            "questions about their preferences, people, habits or past decisions.",
            input_model=RecallArgs,
            handler=recall,
            risk=RiskLevel.READ_ONLY,
            timeout_s=10,
        ),
        ToolSpec(
            id="memory.forget",
            model_name="memory_forget",
            display_name="Forget",
            description="Delete a remembered fact when the user asks you to forget it.",
            input_model=ForgetArgs,
            handler=forget,
            risk=RiskLevel.LOCAL_CHANGE,
            timeout_s=10,
        ),
    ]
