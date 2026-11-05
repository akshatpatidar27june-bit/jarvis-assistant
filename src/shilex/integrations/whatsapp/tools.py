"""whatsapp_send: resolve the recipient by phone, confirm, send, verify."""

from __future__ import annotations

from collections.abc import Callable

from pydantic import BaseModel, Field

from shilex.integrations.whatsapp.web import WhatsAppDriver, phone_digits
from shilex.personal.contact_tools import ambiguity_result
from shilex.personal.contacts import ContactBook, IdentityKind, Match
from shilex.safety.confirmation import ConfirmationPreview, PreviewField
from shilex.safety.risk import Permission, RiskLevel
from shilex.tools.context import ToolContext
from shilex.tools.spec import ToolResult, ToolSpec


class SendArgs(BaseModel):
    to: str = Field(
        min_length=1, max_length=120, description="Saved contact name/alias or a phone number."
    )
    message: str = Field(min_length=1, max_length=4000, description="Exact message text to send.")


class PreparedMessage(BaseModel):
    name: str
    phone: str  # international digits, no '+'
    message: str
    known: bool = True  # the number belongs to a saved contact
    why: str = ""  # how the recipient was picked, when it wasn't spelled out


UNKNOWN_WARNING = (
    "This number isn't saved in your contacts. Check it carefully — voice approval is off "
    "for unknown numbers."
)


def _pretty(phone: str) -> str:
    return f"+{phone}"


def whatsapp_tools(
    driver: WhatsAppDriver, contacts: ContactBook, country_code: Callable[[], str]
) -> list[ToolSpec]:
    async def prepare(args: SendArgs, ctx: ToolContext) -> PreparedMessage | ToolResult:
        target = args.to.strip()
        direct = phone_digits(target, country_code()) if any(c.isdigit() for c in target) else None
        if direct:
            # Never trust a bare number: show whose it is, or flag it as unknown.
            with ctx.reporter.step("Find contact"):
                owner = await contacts.owner_of_number(direct)
            return PreparedMessage(
                name=owner.name if owner else "",
                phone=direct,
                message=args.message.strip(),
                known=owner is not None,
            )
        with ctx.reporter.step("Find contact"):
            res = await contacts.resolve(target)
            if res.kind is Match.AMBIGUOUS:
                return ambiguity_result(target, res, IdentityKind.WHATSAPP)
            if res.contact is None:
                problem = contacts.lookup_problem()
                if problem:
                    return ToolResult.failure(
                        "permission_needed",
                        f"Couldn't search the user's contacts: {problem}. Tell the user this, "
                        "or ask for the number.",
                    )
                return ToolResult.failure(
                    "not_found",
                    f"'{target}' isn't in contacts. Ask for their WhatsApp number "
                    "(and offer to save it).",
                )
            contact = res.contact
            numbers = contact.identities.get(IdentityKind.WHATSAPP) or contact.identities.get(
                IdentityKind.PHONE, []
            )
            distinct = list(
                dict.fromkeys(d for d in (phone_digits(n, country_code()) for n in numbers) if d)
            )
            why = res.usage_note(target)
            if len(distinct) > 1 and contacts.usage is not None:
                favourite = await contacts.usage.prefer_number(distinct)
                if favourite is not None:
                    distinct = [favourite]
                    why = (why + " " if why else "") + "Using the number you message most."
            if len(distinct) > 1:
                return ToolResult.failure(
                    "ambiguous",
                    f"{contact.name} has several numbers. Ask which one to use, then call "
                    "again with that number as `to`.",
                    candidates=[f"{contact.name} +{d}" for d in distinct],
                )
            phone = distinct[0] if distinct else None
            if not phone:
                return ToolResult.failure(
                    "needs_clarification",
                    f"{contact.name} has no WhatsApp number saved. Ask the user for it.",
                )
            ctx.reporter.note(f"{contact.name} ({_pretty(phone)})")
            if why:
                ctx.reporter.note(why)
        return PreparedMessage(
            name=contact.name, phone=phone, message=args.message.strip(), why=why
        )

    def preview(p: BaseModel) -> ConfirmationPreview:
        if not isinstance(p, PreparedMessage):
            return ConfirmationPreview(title="Send WhatsApp message")
        if not p.known:
            return ConfirmationPreview(
                title=f"Send WhatsApp message to {_pretty(p.phone)}",
                fields=(
                    PreviewField(label="To", value=f"{_pretty(p.phone)} (not in your contacts)"),
                    PreviewField(label="Message", value=p.message),
                ),
                warning=UNKNOWN_WARNING,
            )
        return ConfirmationPreview(
            title=f"Send WhatsApp message to {p.name}",
            summary=p.why,
            fields=(
                PreviewField(label="To", value=f"{p.name} ({_pretty(p.phone)})"),
                PreviewField(label="Message", value=p.message),
            ),
        )

    def risk_for(p: BaseModel) -> RiskLevel:
        # A message to a number nobody saved needs a click, never just a "yes".
        if isinstance(p, PreparedMessage) and not p.known:
            return RiskLevel.DESTRUCTIVE
        return RiskLevel.EXTERNAL_COMMS

    async def send(p: PreparedMessage, ctx: ToolContext) -> ToolResult:
        with ctx.reporter.step("Open WhatsApp chat"):
            pass  # opened inside driver.send; kept as a visible step for the timeline
        with ctx.reporter.step("Send"):
            receipt = await driver.send(p.phone, p.message)
        with ctx.reporter.step("Verify"):
            ctx.reporter.note(receipt.detail)
            if not receipt.verified:
                return ToolResult.failure(
                    "unverified", f"Couldn't confirm delivery: {receipt.detail}"
                )
        if contacts.usage is not None:
            await contacts.usage.record(IdentityKind.PHONE, p.phone)
        return ToolResult.success(f"WhatsApp message sent to {p.name or _pretty(p.phone)}.")

    return [
        ToolSpec(
            id="whatsapp.send",
            model_name="whatsapp_send",
            display_name="Send WhatsApp message",
            description="Send a WhatsApp message to a saved contact (by name/alias) or a phone "
            "number. Write the exact final message. The user must approve before it is sent. "
            "If the contact has no number, ask for it and offer to save it with contacts_save.",
            input_model=SendArgs,
            handler=send,
            prepare=prepare,
            preview=preview,
            risk=RiskLevel.EXTERNAL_COMMS,
            risk_for=risk_for,
            permissions=frozenset({Permission.NETWORK}),
            planned_steps=("Find contact", "Open WhatsApp chat", "Send", "Verify"),
            timeout_s=90,
        )
    ]
