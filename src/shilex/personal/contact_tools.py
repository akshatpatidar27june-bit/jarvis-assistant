"""Contact tools: find, save (local), delete (click to confirm)."""

from __future__ import annotations

from collections.abc import Callable

from pydantic import BaseModel, Field

from shilex.personal.contacts import ContactBook, IdentityKind, Match, Resolution
from shilex.safety.confirmation import ConfirmationPreview, PreviewField
from shilex.safety.risk import RiskLevel
from shilex.tools.context import ToolContext
from shilex.tools.spec import ToolResult, ToolSpec


class FindArgs(BaseModel):
    query: str = Field(
        default="",
        max_length=100,
        description="Name, nickname, part of the name, a number, or 3-6 of its digits. "
        "Empty = how many contacts are available "
        "and whether Google Contacts are synced.",
    )


class SaveArgs(BaseModel):
    name: str = Field(
        min_length=1, max_length=120, description="Full display name, e.g. 'Rahul Patel'."
    )
    contact_id: str | None = Field(default=None, description="Set to edit an existing contact.")
    aliases: list[str] = Field(
        default_factory=list,
        max_length=20,
        description="Other names the user uses: 'Rahul bhai', 'College Rahul'.",
    )
    emails: list[str] = Field(default_factory=list, max_length=10)
    phones: list[str] = Field(default_factory=list, max_length=10)
    whatsapp: list[str] = Field(default_factory=list, max_length=5, description="WhatsApp numbers.")
    notes: str | None = Field(default=None, max_length=1000)


class DeleteArgs(BaseModel):
    contact_id: str = Field(min_length=1, max_length=64)


class PreparedDelete(BaseModel):
    contact_id: str
    name: str


def ambiguity_result(query: str, res: Resolution, kind: IdentityKind | None = None) -> ToolResult:
    def label(c: object) -> str:
        from shilex.personal.contacts import Contact

        assert isinstance(c, Contact)
        extra = c.first(kind) if kind else None
        return f"{c.name} <{extra}>" if extra else c.name

    return ToolResult.failure(
        "ambiguous",
        f"More than one contact matches '{query}'. Ask the user which one.",
        candidates=[label(c) for c in res.candidates],
    )


def contact_tools(book: ContactBook, synced: Callable[[], str] = lambda: "") -> list[ToolSpec]:
    """``synced`` describes the Google Contacts copy, e.g. "637 synced at 22:39"."""

    async def find(args: FindArgs, ctx: ToolContext) -> ToolResult:
        with ctx.reporter.step("Look up contacts"):
            if not args.query.strip():
                own = await book.all()
                google = synced() or "not synced (Google isn't connected)"
                return ToolResult.success(
                    f"Google Contacts: {google}. Saved in the app with nicknames: {len(own)}. "
                    "Search by name to look someone up.",
                    app_contacts=[p.to_dict() for p in own[:30]],
                )
            else:
                res = await book.resolve(args.query)
                people = list(res.candidates)
        problem = book.lookup_problem() if not people else ""
        if problem:
            return ToolResult.failure(
                "permission_needed",
                "No match in the app's contacts, and the address book can't be searched: "
                f"{problem}. Tell the user this.",
            )
        if not people and any("\u0900" <= ch <= "\u097f" for ch in args.query):
            return ToolResult.success(
                "0 contact(s). Names are saved in English letters: search again with the "
                "English spelling of this name before telling the user it isn't saved.",
                contacts=[],
            )
        return ToolResult.success(
            f"{len(people)} contact(s).", contacts=[p.to_dict() for p in people]
        )

    async def save(args: SaveArgs, ctx: ToolContext) -> ToolResult:
        contact_id = args.contact_id
        if contact_id is None:
            existing = await book.resolve(args.name)
            same_name = [
                c for c in existing.candidates if c.name.lower() == args.name.strip().lower()
            ]
            if existing.kind is Match.FOUND and same_name:
                contact_id = same_name[0].id
        with ctx.reporter.step("Save contact"):
            contact = await book.save(
                args.name.strip(),
                contact_id=contact_id,
                aliases=args.aliases,
                emails=args.emails,
                phones=args.phones,
                whatsapp=args.whatsapp,
                notes=args.notes,
            )
        verb = "Updated" if contact_id else "Saved"
        return ToolResult.success(f"{verb} {contact.name}.", contact=contact.to_dict())

    async def prepare_delete(args: DeleteArgs, ctx: ToolContext) -> PreparedDelete | ToolResult:
        contact = await book.get(args.contact_id)
        if contact is None:
            return ToolResult.failure("not_found", "That contact doesn't exist.")
        return PreparedDelete(contact_id=contact.id, name=contact.name)

    def preview(p: BaseModel) -> ConfirmationPreview:
        name = p.name if isinstance(p, PreparedDelete) else "contact"
        return ConfirmationPreview(
            title=f"Delete contact {name}",
            fields=(PreviewField(label="Contact", value=name),),
        )

    async def delete(p: PreparedDelete, ctx: ToolContext) -> ToolResult:
        with ctx.reporter.step("Delete contact"):
            await book.delete(p.contact_id)
        return ToolResult.success(f"Deleted {p.name}.")

    return [
        ToolSpec(
            id="contacts.find",
            model_name="contacts_find",
            display_name="Look up contact",
            description="Find people in the user's contacts by name, nickname, words of "
            "the name (in any order) or a few digits of their number. Names are usually saved "
            "in English letters: for a name said in Hindi script (दीदी, मम्मी) search the "
            "English spelling (Didi, Mummy).",
            input_model=FindArgs,
            handler=find,
            risk=RiskLevel.READ_ONLY,
            timeout_s=10,
        ),
        ToolSpec(
            id="contacts.save",
            model_name="contacts_save",
            display_name="Save contact",
            description="Create or update a local contact (aliases, emails, phones, WhatsApp). "
            "Only when the user asks to save or update someone.",
            input_model=SaveArgs,
            handler=save,
            risk=RiskLevel.LOCAL_CHANGE,
            timeout_s=10,
        ),
        ToolSpec(
            id="contacts.delete",
            model_name="contacts_delete",
            display_name="Delete contact",
            description="Delete a local contact (id from contacts_find). "
            "The user must click to approve.",
            input_model=DeleteArgs,
            handler=delete,
            prepare=prepare_delete,
            preview=preview,
            risk=RiskLevel.DESTRUCTIVE,
            timeout_s=10,
        ),
    ]
