"""The assistant's own app: open its pages and switch its features.

Opening a page is harmless. Turning a feature ON widens what the assistant
can access, so it needs the user's approval (click or voice); turning one
OFF is always allowed at once.
"""

from __future__ import annotations

from collections.abc import Callable
from enum import StrEnum
from typing import ClassVar

from pydantic import BaseModel, Field

from shilex.config.schema import AppSettings
from shilex.core.events import EventBus, EventPayload
from shilex.safety.confirmation import ConfirmationPreview, PreviewField
from shilex.safety.risk import RiskLevel
from shilex.tools.context import ToolContext
from shilex.tools.spec import ToolResult, ToolSpec

PAGES = {"home": 0, "memory": 1, "contacts": 2, "connections": 3, "diagnostics": 4, "settings": 5}
SETTINGS_SECTIONS = (
    "General", "Voice", "AI", "Connections", "Phone remote", "Privacy", "Permissions",
    "Appearance", "Routines", "Updates", "Account", "Advanced",
)  # fmt: skip
FEATURE_NAMES = {
    "gmail": "Gmail",
    "mail": "Email (other)",
    "calendar": "Google Calendar",
    "contacts": "Contacts",
    "whatsapp": "WhatsApp",
    "calls": "Calls",
    "screen": "Screen",
    "computer_control": "Control apps",
    "music": "Music control",
    "memory": "Memory",
}


class NavigateRequested(EventPayload):
    event_type: ClassVar[str] = "ui.navigate"

    page: int
    section: str = ""


class Page(StrEnum):
    HOME = "home"
    MEMORY = "memory"
    CONTACTS = "contacts"
    CONNECTIONS = "connections"
    DIAGNOSTICS = "diagnostics"
    SETTINGS = "settings"


class OpenPageArgs(BaseModel):
    page: Page = Field(description="Which page of the app to show.")
    section: str = Field(
        default="",
        max_length=40,
        description="For settings: " + ", ".join(SETTINGS_SECTIONS) + ".",
    )


class Feature(StrEnum):
    GMAIL = "gmail"
    MAIL = "mail"
    CALENDAR = "calendar"
    CONTACTS = "contacts"
    WHATSAPP = "whatsapp"
    CALLS = "calls"
    SCREEN = "screen"
    COMPUTER_CONTROL = "computer_control"
    MUSIC = "music"
    MEMORY = "memory"


class SwitchArgs(BaseModel):
    feature: Feature
    on: bool = Field(description="true to turn on, false to turn off.")


def app_tools(
    bus: EventBus,
    settings: Callable[[], AppSettings],
    update: Callable[[Callable[[AppSettings], None]], object],
) -> list[ToolSpec]:
    async def open_page(args: OpenPageArgs, ctx: ToolContext) -> ToolResult:
        wanted = args.section.strip().lower()
        section = next((s for s in SETTINGS_SECTIONS if s.lower() == wanted), "")
        bus.publish(NavigateRequested(page=PAGES[args.page.value], section=section))
        where = f"{args.page.value.title()}" + (f" → {section}" if section else "")
        return ToolResult.success(f"Showing {where} in the app.")

    def preview(args: BaseModel) -> ConfirmationPreview:
        assert isinstance(args, SwitchArgs)
        name = FEATURE_NAMES[args.feature.value]
        if not args.on:
            return ConfirmationPreview(title=f"Turn off {name}")
        return ConfirmationPreview(
            title=f"Turn on {name}",
            fields=(PreviewField(label="Effect", value=f"The assistant may use {name} again."),),
        )

    def risk_for(args: BaseModel) -> RiskLevel:
        # Widening access needs approval; narrowing it never does.
        if isinstance(args, SwitchArgs) and args.on:
            return RiskLevel.EXTERNAL_COMMS
        return RiskLevel.LOCAL_CHANGE

    async def switch(args: SwitchArgs, ctx: ToolContext) -> ToolResult:
        name = FEATURE_NAMES[args.feature.value]
        if getattr(settings().features, args.feature.value) == args.on:
            return ToolResult.success(f"{name} is already {'on' if args.on else 'off'}.")

        def mutate(current: AppSettings) -> None:
            setattr(current.features, args.feature.value, args.on)

        update(mutate)
        return ToolResult.success(f"{name} is now {'on' if args.on else 'off'}.")

    return [
        ToolSpec(
            id="app.open_page",
            model_name="app_open_page",
            display_name="Open app page",
            description="Show a page of this assistant's own app (not macOS System Settings), "
            "e.g. connections, contacts, or settings with a section like 'Phone remote'.",
            input_model=OpenPageArgs,
            handler=open_page,
            risk=RiskLevel.READ_ONLY,
            timeout_s=5,
        ),
        ToolSpec(
            id="app.switch_feature",
            model_name="app_switch_feature",
            display_name="Switch feature",
            description="Turn one of the assistant's own features on or off (Gmail, Calendar, "
            "Contacts, WhatsApp, calls, screen, app control, music, memory). Turning on needs the "
            "user's approval.",
            input_model=SwitchArgs,
            handler=switch,
            preview=preview,
            risk=RiskLevel.LOCAL_CHANGE,
            risk_for=risk_for,
            timeout_s=5,
        ),
    ]
