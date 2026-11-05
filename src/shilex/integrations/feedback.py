"""send_feedback: the user's feedback, by email to the team, after approval.

Only offered when the app has a feedback address (branding.FEEDBACK_EMAIL).
Sent from the user's connected Gmail or other email account (their choice of
words, visible in the approval). Without an email account, the Mail app opens
with the message filled in and the user presses Send. A diagnostic summary
(redacted: no keys, emails or phone numbers) is added only when asked.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Literal

from pydantic import BaseModel, Field

from shilex.branding import APP_DISPLAY_NAME, FEEDBACK_EMAIL
from shilex.core.errors import ShilexError
from shilex.integrations.compose import compose_url
from shilex.integrations.google.gmail import GmailClient, build_raw
from shilex.integrations.mail.client import MailClient
from shilex.safety.confirmation import ConfirmationPreview, PreviewField
from shilex.safety.risk import Permission, RiskLevel
from shilex.tools.context import ToolContext
from shilex.tools.spec import ToolResult, ToolSpec
from shilex.version import APP_VERSION


class FeedbackArgs(BaseModel):
    message: str = Field(
        min_length=3,
        max_length=4000,
        description="The user's feedback in their own words (tidy only the grammar).",
    )
    include_report: bool = Field(
        default=False,
        description="Add a diagnostic summary (no personal data). Only if the user agrees.",
    )


class PreparedFeedback(BaseModel):
    via: Literal["gmail", "mail", "mailto"]
    sender: str
    subject: str
    body: str
    with_report: bool = False


def feedback_tools(
    gmail: GmailClient,
    mail: Callable[[], MailClient],  # the first connected other-email account
    use_gmail: Callable[[], bool],
    use_mail: Callable[[], bool],
    report: Callable[[], Awaitable[str]],
    open_url: Callable[[str], Awaitable[None]],
    address: str = FEEDBACK_EMAIL,
) -> list[ToolSpec]:
    if not address:
        return []

    async def prepare(args: FeedbackArgs, ctx: ToolContext) -> PreparedFeedback:
        first = " ".join(args.message.split()[:8])
        subject = f"{APP_DISPLAY_NAME} feedback: {first}"[:120]
        body = f"{args.message.strip()}\n\n— Sent from {APP_DISPLAY_NAME} {APP_VERSION}"
        if args.include_report:
            with ctx.reporter.step("Diagnostic summary"):
                body += "\n\n" + await report()
        via: Literal["gmail", "mail", "mailto"]
        if use_gmail() and gmail.account:
            via, sender = "gmail", gmail.account
        elif use_mail() and mail().address:
            via, sender = "mail", mail().address
        else:
            via, sender = "mailto", "your Mail app"
        return PreparedFeedback(
            via=via, sender=sender, subject=subject, body=body, with_report=args.include_report
        )

    def preview(p: BaseModel) -> ConfirmationPreview:
        if not isinstance(p, PreparedFeedback):
            return ConfirmationPreview(title="Send feedback")
        how = (
            "Opens the Mail app with this message; you press Send there."
            if p.via == "mailto"
            else ""
        )
        return ConfirmationPreview(
            title=f"Send feedback to the {APP_DISPLAY_NAME} team",
            summary=how,
            fields=(
                PreviewField(label="From", value=p.sender),
                PreviewField(label="To", value=address),
                PreviewField(label="Subject", value=p.subject),
                PreviewField(label="Message", value=p.body),
            ),
        )

    async def send(p: PreparedFeedback, ctx: ToolContext) -> ToolResult:
        with ctx.reporter.step("Send"):
            try:
                if p.via == "gmail":
                    await gmail.send(build_raw(to=address, subject=p.subject, body=p.body))
                elif p.via == "mail":
                    await mail().send(address, p.subject, p.body)
                else:
                    await open_url(mailto(p.subject, p.body, address))
            except ShilexError as exc:
                return ToolResult.failure("feedback_failed", exc.user_message)
        if p.via == "mailto":
            return ToolResult.success(
                "Opened the Mail app with the feedback. NOT sent yet: the user presses Send."
            )
        return ToolResult.success(f"Feedback sent to the team from {p.sender}.")

    return [
        ToolSpec(
            id="feedback.send",
            model_name="send_feedback",
            display_name="Send feedback",
            description=f"Send the user's feedback, idea or problem report to the "
            f"{APP_DISPLAY_NAME} team ({address}) by email, after their approval. "
            "Ask before including a diagnostic summary.",
            input_model=FeedbackArgs,
            handler=send,
            prepare=prepare,
            preview=preview,
            risk=RiskLevel.EXTERNAL_COMMS,
            permissions=frozenset({Permission.NETWORK}),
            planned_steps=("Send",),
            timeout_s=60,
        )
    ]


def mailto(subject: str, body: str, address: str = FEEDBACK_EMAIL) -> str:
    return compose_url(address, subject, body)[0]
