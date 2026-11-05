"""call_contact: phone or FaceTime calls from the Mac, after the user's approval.

The Mac places phone calls through the user's iPhone ("Calls from iPhone" in
FaceTime settings) when it opens a ``tel:`` link; ``facetime:`` and
``facetime-audio:`` start FaceTime calls. We only open the link: macOS may ask
the user to press "Call", and we can't see whether the call connects, so the
result never claims it did.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from enum import StrEnum

from pydantic import BaseModel, Field

from shilex.integrations.whatsapp.web import phone_digits
from shilex.personal.contact_tools import ambiguity_result
from shilex.personal.contacts import ContactBook, IdentityKind, Match
from shilex.safety.confirmation import ConfirmationPreview, PreviewField
from shilex.safety.risk import Permission, RiskLevel
from shilex.tools.context import ToolContext
from shilex.tools.spec import ToolResult, ToolSpec

UNKNOWN_WARNING = (
    "This number isn't saved in your contacts. Check it carefully — voice approval is off "
    "for unknown numbers."
)


class Via(StrEnum):
    PHONE = "phone"
    FACETIME_AUDIO = "facetime_audio"
    FACETIME_VIDEO = "facetime_video"


VIA_LABEL = {
    Via.PHONE: "Phone call (via iPhone)",
    Via.FACETIME_AUDIO: "FaceTime audio",
    Via.FACETIME_VIDEO: "FaceTime video",
}
_SCHEME = {Via.PHONE: "tel", Via.FACETIME_AUDIO: "facetime-audio", Via.FACETIME_VIDEO: "facetime"}


class CallArgs(BaseModel):
    who: str = Field(
        min_length=1, max_length=120, description="Saved contact name/alias or a phone number."
    )
    via: Via = Field(
        default=Via.PHONE,
        description="'phone' = normal call through the user's iPhone (default); FaceTime only "
        "when the user asks for it.",
    )


class PreparedCall(BaseModel):
    name: str
    phone: str  # international digits, no '+'
    via: Via
    known: bool = True
    why: str = ""


def call_url(p: PreparedCall) -> str:
    return f"{_SCHEME[p.via]}:+{p.phone}"


def call_tools(
    open_url: Callable[[str], Awaitable[None]],
    contacts: ContactBook,
    country_code: Callable[[], str],
) -> list[ToolSpec]:
    async def prepare(args: CallArgs, ctx: ToolContext) -> PreparedCall | ToolResult:
        target = args.who.strip()
        direct = phone_digits(target, country_code()) if any(c.isdigit() for c in target) else None
        if direct:
            with ctx.reporter.step("Find contact"):
                owner = await contacts.owner_of_number(direct)
            return PreparedCall(
                name=owner.name if owner else "",
                phone=direct,
                via=args.via,
                known=owner is not None,
            )
        with ctx.reporter.step("Find contact"):
            res = await contacts.resolve(target)
            if res.kind is Match.AMBIGUOUS:
                return ambiguity_result(target, res, IdentityKind.PHONE)
            if res.contact is None:
                problem = contacts.lookup_problem()
                if problem:
                    return ToolResult.failure(
                        "permission_needed",
                        f"Couldn't search the user's contacts: {problem}. Tell the user this, "
                        "or ask for the number.",
                    )
                return ToolResult.failure(
                    "not_found", f"'{target}' isn't in contacts. Ask for the number."
                )
            contact = res.contact
            distinct = list(
                dict.fromkeys(
                    d
                    for d in (
                        phone_digits(n, country_code())
                        for n in contact.identities.get(IdentityKind.PHONE, [])
                    )
                    if d
                )
            )
            why = res.usage_note(target)
            if len(distinct) > 1 and contacts.usage is not None:
                favourite = await contacts.usage.prefer_number(distinct)
                if favourite is not None:
                    distinct = [favourite]
                    why = (why + " " if why else "") + "Using the number you contact most."
            if len(distinct) > 1:
                return ToolResult.failure(
                    "ambiguous",
                    f"{contact.name} has several numbers. Ask which one to call, then call "
                    "again with that number as `who`.",
                    candidates=[f"{contact.name} +{d}" for d in distinct],
                )
            if not distinct:
                return ToolResult.failure(
                    "needs_clarification",
                    f"{contact.name} has no phone number saved. Ask the user for it.",
                )
            ctx.reporter.note(f"{contact.name} (+{distinct[0]})")
            if why:
                ctx.reporter.note(why)
        return PreparedCall(name=contact.name, phone=distinct[0], via=args.via, why=why)

    def preview(p: BaseModel) -> ConfirmationPreview:
        if not isinstance(p, PreparedCall):
            return ConfirmationPreview(title="Call")
        who = f"{p.name} (+{p.phone})" if p.known else f"+{p.phone} (not in your contacts)"
        return ConfirmationPreview(
            title=f"Call {p.name if p.known else '+' + p.phone}",
            summary=p.why,
            fields=(
                PreviewField(label="To", value=who),
                PreviewField(label="How", value=VIA_LABEL[p.via]),
            ),
            warning=None if p.known else UNKNOWN_WARNING,
        )

    def risk_for(p: BaseModel) -> RiskLevel:
        # Calling a number nobody saved needs a click, never just a "yes".
        if isinstance(p, PreparedCall) and not p.known:
            return RiskLevel.DESTRUCTIVE
        return RiskLevel.EXTERNAL_COMMS

    async def call(p: PreparedCall, ctx: ToolContext) -> ToolResult:
        with ctx.reporter.step("Start call"):
            await open_url(call_url(p))
        if contacts.usage is not None:
            await contacts.usage.record(IdentityKind.PHONE, p.phone)
        who = p.name or f"+{p.phone}"
        return ToolResult.success(
            f"Opened a {VIA_LABEL[p.via].lower()} to {who} on the Mac. macOS may show a Call "
            "button to press. You can't see whether it connects; don't say it did.",
        )

    return [
        ToolSpec(
            id="calls.start",
            model_name="call_contact",
            display_name="Call",
            description="Call a saved contact (by name/alias) or a phone number from the Mac: a "
            "normal phone call through the user's iPhone, or FaceTime audio/video when asked. "
            "The user must approve first.",
            input_model=CallArgs,
            handler=call,
            prepare=prepare,
            preview=preview,
            risk=RiskLevel.EXTERNAL_COMMS,
            risk_for=risk_for,
            permissions=frozenset({Permission.BROWSER_OPEN}),
            planned_steps=("Find contact", "Start call"),
            timeout_s=30,
        )
    ]
