"""email_compose: open a ready-to-send email in Gmail, Outlook or the Mail app.

Needs no email account in the app (no Google sign-in): the browser or mail app
opens with the email filled in, and the user presses Send there. So nothing is
sent by the app, and the user sees the email before it goes. The recipient comes
from the user's words or contacts, never a guess (several matches: ask).
"""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from typing import Literal
from urllib.parse import quote, urlencode

from pydantic import BaseModel, Field

from shilex.personal.contact_tools import ambiguity_result
from shilex.personal.contacts import ContactBook, IdentityKind, Match
from shilex.safety.risk import Permission, RiskLevel
from shilex.tools.context import ToolContext
from shilex.tools.spec import ToolResult, ToolSpec

MAILTO_MAX = 1800  # mail apps cut long mailto links
WEB_MAX = 6000  # Gmail and Outlook links stay well under browsers' limits
_EMAIL_RE = re.compile(r"^[^@\s<>]+@[^@\s<>]+\.[^@\s<>]+$")

Via = Literal["gmail", "outlook", "mail_app"]
_NAMES: dict[str, str] = {"gmail": "Gmail", "outlook": "Outlook", "mail_app": "the Mail app"}


class ComposeArgs(BaseModel):
    to: str = Field(
        default="",
        max_length=200,
        description="Email address or a saved contact's name. Leave empty if the user "
        "will fill it in.",
    )
    subject: str = Field(default="", max_length=200)
    body: str = Field(default="", max_length=20_000, description="The full email text.")
    via: Via = Field(
        default="gmail",
        description="Where to open it: 'gmail' (in the browser), 'outlook' (Outlook on "
        "the web) or 'mail_app' (the computer's default mail app).",
    )


def _cut(text: str, limit: int) -> tuple[str, bool]:
    return (text[:limit] + "\n…", True) if len(text) > limit else (text, False)


def compose_url(to: str, subject: str, body: str, via: Via = "mail_app") -> tuple[str, bool]:
    """The link that opens the filled-in email, and whether the body had to be cut."""
    body, cut = _cut(body, MAILTO_MAX if via == "mail_app" else WEB_MAX)
    if via == "gmail":
        query = {"view": "cm", "fs": "1", "to": to, "su": subject, "body": body}
        return "https://mail.google.com/mail/?" + urlencode(query, quote_via=quote), cut
    if via == "outlook":
        query = {"to": to, "subject": subject, "body": body}
        base = "https://outlook.office.com/mail/deeplink/compose?"
        return base + urlencode(query, quote_via=quote), cut
    query = {"subject": subject, "body": body}
    return f"mailto:{quote(to, safe='@')}?" + urlencode(query, quote_via=quote), cut


def compose_tools(
    open_url: Callable[[str], Awaitable[None]], contacts: ContactBook | None = None
) -> list[ToolSpec]:
    async def compose(args: ComposeArgs, ctx: ToolContext) -> ToolResult:
        to = args.to.strip()
        if to and not _EMAIL_RE.match(to):
            if contacts is None:
                return ToolResult.failure("not_found", f"Ask the user for {to}'s email address.")
            res = await contacts.resolve(to, need=IdentityKind.EMAIL)
            if res.kind is Match.AMBIGUOUS:
                return ambiguity_result(to, res, IdentityKind.EMAIL)
            address = res.contact.first(IdentityKind.EMAIL) if res.contact else None
            if not address:
                return ToolResult.failure(
                    "not_found", f"No saved email address for '{to}'. Ask the user for it."
                )
            ctx.reporter.note(f"{res.contact.name if res.contact else to} <{address}>")
            to = address
        url, cut = compose_url(to, args.subject.strip(), args.body.strip(), args.via)
        where = _NAMES[args.via]
        with ctx.reporter.step(f"Open in {where}"):
            await open_url(url)
        note = " The text was too long and was cut; tell the user to paste the rest." if cut else ""
        return ToolResult.success(
            f"Opened the email in {where}{' to ' + to if to else ''}. NOT sent: the user "
            f"checks it and presses Send there. Don't say it was sent.{note}",
            to=to,
        )

    return [
        ToolSpec(
            id="compose.email",
            model_name="email_compose",
            display_name="Write email",
            description="Open a filled-in email (to, subject, text) in Gmail in the browser, "
            "Outlook on the web or the Mail app, for the user to check and send. Use this "
            "when no email account is connected here, or when the user asks for it.",
            input_model=ComposeArgs,
            handler=compose,
            risk=RiskLevel.LOCAL_CHANGE,
            permissions=frozenset({Permission.NETWORK}),
            timeout_s=20,
        )
    ]
