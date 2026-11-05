"""clipboard_read / clipboard_copy: the text the user copied, only when they ask.

Nothing watches the clipboard. Reading refuses things that look like secrets
(passwords, API keys, tokens, one-time codes) so they never reach the AI;
copying puts an answer back for the user to paste.
"""

from __future__ import annotations

import asyncio
import re

from pydantic import BaseModel, Field

from shilex.platform import clipboard
from shilex.safety.risk import RiskLevel
from shilex.tools.context import ToolContext
from shilex.tools.spec import ToolResult, ToolSpec

MAX_READ = 12_000
_SECRET_PATTERNS = (
    r"AIza[0-9A-Za-z_\-]{30,}", r"\bsk-[A-Za-z0-9_\-]{16,}", r"\bgh[pousr]_[A-Za-z0-9]{20,}",
    r"GOCSPX-[0-9A-Za-z_\-]{10,}", r"ya29\.[0-9A-Za-z_\-]+", r"(?i:bearer)\s+[A-Za-z0-9._\-]{16,}",
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----", r"\bxox[abpr]-[A-Za-z0-9-]{10,}",
    r"\b(?i:password|passwd|pwd|secret|api[_-]?key|token)\s*[:=]\s*\S+",
)  # fmt: skip
SECRET_RE = re.compile("|".join(_SECRET_PATTERNS))


def looks_secret(text: str) -> bool:
    """A password, key, token or one-time code rather than ordinary text."""
    stripped = text.strip()
    if SECRET_RE.search(stripped):
        return True
    if re.fullmatch(r"\d{4,8}", stripped):  # an OTP
        return True
    # One "word" mixing letters with digits/symbols, like a generated password.
    single = " " not in stripped and 8 <= len(stripped) <= 128 and "\n" not in stripped
    if single and not re.match(r"https?://|www\.", stripped) and "@" not in stripped:
        kinds = sum(
            bool(re.search(pattern, stripped)) for pattern in (r"[a-z]", r"[A-Z]", r"\d", r"[^\w]")
        )
        return kinds >= 3
    return False


class ReadArgs(BaseModel):
    pass


class CopyArgs(BaseModel):
    text: str = Field(min_length=1, max_length=20_000, description="Exactly what to copy.")


def clipboard_tools() -> list[ToolSpec]:
    async def read(args: ReadArgs, ctx: ToolContext) -> ToolResult:
        try:
            text = await asyncio.to_thread(clipboard.get_text)
        except (clipboard.ClipboardError, OSError):
            return ToolResult.failure("unavailable", "I couldn't read the clipboard.")
        if not text.strip():
            return ToolResult.failure("empty", "The clipboard has no text (copy some first).")
        if looks_secret(text):
            return ToolResult.failure(
                "looks_secret",
                "The clipboard looks like a password, key or code, so I didn't read it. "
                "Copy the text you meant and ask again.",
            )
        note = f"\n[Only the first {MAX_READ} characters.]" if len(text) > MAX_READ else ""
        return ToolResult.success(text[:MAX_READ] + note)

    async def copy(args: CopyArgs, ctx: ToolContext) -> ToolResult:
        try:
            await asyncio.to_thread(clipboard.set_text, args.text)
        except (clipboard.ClipboardError, OSError):
            return ToolResult.failure("unavailable", "I couldn't copy that.")
        return ToolResult.success(f"Copied {len(args.text)} characters; ready to paste.")

    return [
        ToolSpec(
            id="system.clipboard_read",
            model_name="clipboard_read",
            display_name="Read clipboard",
            description="The text the user copied. Only when they refer to it ('jo copy kiya "
            "hai', 'my clipboard', 'what I copied') — e.g. to translate, summarise, explain or "
            "fix it. Refuses passwords/keys/codes.",
            input_model=ReadArgs,
            handler=read,
            risk=RiskLevel.READ_ONLY,
            timeout_s=10,
        ),
        ToolSpec(
            id="system.clipboard_copy",
            model_name="clipboard_copy",
            display_name="Copy to clipboard",
            description="Put text on the clipboard so the user can paste it (e.g. a translation "
            "or corrected text). Replaces what was copied before; do it when asked or offered.",
            input_model=CopyArgs,
            handler=copy,
            risk=RiskLevel.LOCAL_CHANGE,
            timeout_s=10,
        ),
    ]
