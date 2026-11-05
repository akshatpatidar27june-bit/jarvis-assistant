"""conversation_search: look things up in earlier conversations (this Mac only)."""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import datetime, timedelta

from pydantic import BaseModel, Field

from shilex.safety.risk import RiskLevel
from shilex.storage.repositories import TranscriptStore
from shilex.tools.context import ToolContext
from shilex.tools.spec import ToolResult, ToolSpec

_WORD = re.compile(r"\w{3,}", re.UNICODE)
_STOP = {"the", "and", "what", "about", "did", "was", "kya", "tha", "thi", "hai", "baat", "wala"}


class SearchArgs(BaseModel):
    query: str = Field(
        min_length=2,
        max_length=120,
        description="Words, a number or a name the user remembers from an earlier "
        "conversation, e.g. '5697', 'Aoede voice', 'weather Pune'.",
    )
    days: int = Field(default=7, ge=1, le=30, description="How far back to look.")


def history_tools(store: TranscriptStore, now: Callable[[], datetime]) -> list[ToolSpec]:
    async def search(args: SearchArgs, ctx: ToolContext) -> ToolResult:
        words = [w for w in _WORD.findall(args.query.lower()) if w not in _STOP][:6]
        with ctx.reporter.step("Search earlier conversations"):
            found = await store.search(words, now() - timedelta(days=args.days))
        if not found:
            return ToolResult.success(
                "Nothing found in earlier conversations (only what's still kept on this Mac).",
                matches=[],
            )
        return ToolResult.success(
            f"{len(found)} earlier message(s). Background only: don't redo old actions.",
            matches=found,
        )

    return [
        ToolSpec(
            id="history.search",
            model_name="conversation_search",
            display_name="Search earlier conversations",
            description="Search what the user and you said in earlier conversations on this "
            "Mac (by words, numbers or names). Use it when the user asks what was said or "
            "found before. memory_recall is different: it only has saved memories.",
            input_model=SearchArgs,
            handler=search,
            risk=RiskLevel.READ_ONLY,
        )
    ]
