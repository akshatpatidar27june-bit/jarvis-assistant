"""files_find / file_read: the user's documents, on request, read-only.

Short documents go straight back to the live model. Long ones, and specific
questions, are answered by the best connected text AI (the use_best_ai router),
which handles much more text than the voice session should hold.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

from shilex.core.errors import ShilexError
from shilex.integrations.other_ai.client import LABELS
from shilex.personal import files
from shilex.safety.risk import RiskLevel
from shilex.tools.context import ToolContext
from shilex.tools.spec import ToolResult, ToolSpec

DIRECT_CHARS = 12_000  # up to this much goes straight to the live model
ROUTER_CHARS = 400_000  # beyond this the document is cut (a note says so)


class FindArgs(BaseModel):
    query: str = Field(min_length=1, max_length=120, description="Words from the file name.")
    folder: Literal["any", "desktop", "documents", "downloads"] = "any"


class ReadArgs(BaseModel):
    path: str = Field(min_length=1, max_length=1000, description="Full path from files_find.")
    question: str = Field(
        default="", max_length=1000,
        description="What the user wants to know; empty = read or summarise it.",
    )  # fmt: skip


class OpenArgs(BaseModel):
    path: str = Field(min_length=1, max_length=1000, description="Full path from files_find.")


def file_tools(router: Any, show: Callable[[str], None]) -> list[ToolSpec]:
    async def find(args: FindArgs, ctx: ToolContext) -> ToolResult:
        with ctx.reporter.step("Find files"):
            found = await asyncio.to_thread(files.find, args.query, args.folder)
        if not found:
            where = "your Desktop, Documents or Downloads" if args.folder == "any" else args.folder
            return ToolResult.failure(
                "not_found", f"No document matching “{args.query}” in {where}."
            )
        lines = [f"{i}. {f.describe()}" for i, f in enumerate(found, 1)]
        return ToolResult.success(
            "Found:\n" + "\n".join(lines) + "\nIf more than one fits, ask which.",
            files=[{"name": f.path.name, "path": str(f.path)} for f in found],
        )

    async def read(args: ReadArgs, ctx: ToolContext) -> ToolResult:
        path = Path(args.path)
        with ctx.reporter.step(f"Read {path.name}"):
            try:
                text = await asyncio.to_thread(files.read_text, path)
            except files.FileProblem as problem:
                return ToolResult.failure("cant_read", str(problem))
        if not args.question and len(text) <= DIRECT_CHARS:
            return ToolResult.success(f"Contents of {path.name}:\n{text}")
        cut = len(text) > ROUTER_CHARS
        task = (
            (args.question or "Summarise this document clearly: key points, numbers, dates, "
             "names and anything the reader must act on.")
            + f"\n\nDocument “{path.name}”"
            + (" (only the first part fits)" if cut else "")
            + f":\n\n{text[:ROUTER_CHARS]}"
        )  # fmt: skip
        with ctx.reporter.step("Ask the best AI"):
            try:
                answer = await router.run(task, "summarize" if not args.question else "general",
                                          web=False)  # fmt: skip
            except ShilexError as exc:
                return ToolResult.failure("ai_failed", exc.user_message)
        label = LABELS.get(answer.provider, answer.provider)
        if len(answer.text) > 600:
            show(f"[{path.name} · {label} · {answer.model}]\n\n{answer.text}")
        return ToolResult.success(
            f"{label} ({answer.model}) read {path.name}"
            + (" (only the first part)" if cut else "")
            + f":\n{answer.text}"
            + (
                "\n(The full answer is shown in the conversation.)"
                if len(answer.text) > 600
                else ""
            )
        )

    async def open_doc(args: OpenArgs, ctx: ToolContext) -> ToolResult:
        path = Path(args.path)
        with ctx.reporter.step(f"Open {path.name}"):
            try:
                await asyncio.to_thread(files.open_document, path)
            except files.FileProblem as problem:
                return ToolResult.failure("cant_open", str(problem))
        return ToolResult.success(f"Opened {path.name} on the screen.")

    return [
        ToolSpec(
            id="files.find",
            model_name="files_find",
            display_name="Find documents",
            description="Find the user's documents by file name in Desktop, Documents and "
            "Downloads (PDF, Word, PowerPoint, text, CSV, web pages). Use when they mention a "
            "file ('Downloads wala invoice PDF').",
            input_model=FindArgs,
            handler=find,
            risk=RiskLevel.READ_ONLY,
            timeout_s=30,
        ),
        ToolSpec(
            id="files.read",
            model_name="file_read",
            display_name="Read document",
            description="Read, summarise or answer a question about a document found with "
            "files_find (pass its full path and the user's question). Read-only.",
            input_model=ReadArgs,
            handler=read,
            risk=RiskLevel.READ_ONLY,
            timeout_s=240,
        ),
        ToolSpec(
            id="files.open",
            model_name="file_open",
            display_name="Open document",
            description="Open ONE document found with files_find in its usual app so the user "
            "can see it (open_application is only for apps). For several files, ask first.",
            input_model=OpenArgs,
            handler=open_doc,
            risk=RiskLevel.LOCAL_CHANGE,
            timeout_s=30,
        ),
    ]
