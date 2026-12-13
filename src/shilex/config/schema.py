"""Persisted user settings.

Secrets never live here — only references to CredentialStore keys. Every
section has safe defaults so a missing or partial file always loads.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from shilex.version import SETTINGS_SCHEMA_VERSION


class _Section(BaseModel):
    model_config = ConfigDict(extra="ignore", validate_assignment=True)


class GeneralSettings(_Section):
    # Hint for the model; the assistant still follows whatever mix the user speaks.
    preferred_reply_language: Literal["auto", "english", "hindi", "hinglish"] = "auto"
    user_display_name: str = ""
    # Used for phone numbers saved without a country code (India = 91).
    default_country_code: str = Field(default="91", pattern=r"^\d{1,3}$")
    city: str = Field(default="", max_length=80)  # for weather
    # Closing the window keeps the assistant running in the menu bar (off: close quits).
    keep_in_menu_bar: bool = False
    open_at_login: bool = False  # installed app only
    # First conversation each morning starts with a short briefing (may mention emails).
    morning_briefing: bool = False
    setup_done: bool = False  # the first-run setup screen was finished
    license_accepted: str = ""  # LICENSE_VERSION the user agreed to at first launch


class VoiceSettings(_Section):
    input_device: str | None = None  # None = system default
    output_device: str | None = None
    # The mic button starts listening; it stays on until ``listen_timeout_s``
    # passes without speech.
    listen_timeout_s: int = Field(default=45, ge=10, le=600)
    # Mute the mic while the assistant speaks (prevents echo without headphones).
    half_duplex: bool = True
    # ...but not while headphones are in use (then the user can interrupt by voice).
    headphones_auto: bool = True
    # Experimental: cancel the assistant's own voice from the mic (audio/echo.py), so the
    # user can interrupt, or say "stop", on laptop speakers too.
    echo_cancel: bool = False
    voice_confirmation: bool = True
    # While music or a video plays, answer only speech that starts with the assistant's name.
    wake_word_during_media: bool = True
    assistant_voice: str = "Puck"


class AISettings(_Section):
    provider: Literal["gemini_live"] = "gemini_live"
    model: str = "gemini-3.1-flash-live-preview"
    # Web search: "google" = Google Search through Gemini (needs a billed Gemini plan),
    # "brave" = Brave Search API (free tier, own key), "off" = none.
    search: Literal["off", "google", "brave"] = "off"
    idle_disconnect_minutes: int = Field(default=10, ge=1, le=120)
    # What the user speaks; keeps the recogniser from turning music into Korean/Japanese.
    speech_languages: list[str] = Field(default_factory=lambda: ["en-IN", "hi-IN"], max_length=4)
    connect_on_startup: bool = True
    # Simple commands (open an app, scroll, tabs, keys, "type …") without AI (local/):
    # "cloud" = everything goes to the AI (as before), "hybrid" = simple ones run on this
    # computer first, "local" = nothing is sent to the AI. Offline, simple typed
    # commands run locally in every mode.
    command_mode: Literal["cloud", "hybrid", "local"] = "cloud"
    # Optional second AIs for research (keys in the keychain). The model is picked from
    # the user's account when the key is added, so names never go stale.
    claude_model: str = Field(default="", max_length=80)
    openai_model: str = Field(default="", max_length=80)


class PrivacySettings(_Section):
    clipboard_history: bool = False
    transcript_retention_days: Literal[0, 7, 30] = 7
    # New sessions get a short summary of conversations from before this app start.
    remember_conversations: bool = True
    remember_days: Literal[1, 3, 7] = 3
    share_crash_reports: bool = False


class ScreenSettings(_Section):
    # Live Screen switches itself off after this long without conversation.
    auto_off_minutes: int = Field(default=3, ge=1, le=60)
    # Frames are never sent while one of these apps is in front.
    excluded_apps: list[str] = Field(
        default_factory=lambda: [
            "com.1password.1password",
            "com.agilebits.onepassword7",
            "com.apple.keychainaccess",
            "com.apple.Passwords",
            "com.bitwarden.desktop",
        ]
    )


class PermissionsSettings(_Section):
    # tool_id -> "always_confirm". Users can only make tools stricter.
    stricter_tools: dict[str, Literal["always_confirm"]] = Field(default_factory=dict)
    confirmation_timeout_s: int = Field(default=120, ge=15, le=600)
    # For people who can't use a mouse or keyboard: voice may also approve destructive
    # actions (with a stronger spoken check). Purchases still need a click or the phone.
    hands_free: bool = False
    # "Always allow" rules the user added by clicking the approval card, e.g.
    # "ui.type|ChatGPT" (safety/standing.py decides what may ever be covered).
    always_allow: list[str] = Field(default_factory=list, max_length=100)


class AppearanceSettings(_Section):
    reduce_motion: bool = False
    compact_dashboard: bool = False
    floating_companion: bool = False


class RecordingsSettings(_Section):
    folder: str = ""


class AutomationSettings(_Section):
    # Reserved for routines / proactive features (Milestone 3).
    enabled: bool = False


class UpdateSettings(_Section):
    channel: Literal["stable", "beta"] = "stable"
    check_automatically: bool = True
    download_automatically: bool = True  # verified in the background; installing needs a click


class AdvancedSettings(_Section):
    log_level: Literal["DEBUG", "INFO", "WARNING"] = "INFO"


class FeatureSettings(_Section):
    """What the assistant may use. Off = hidden from the AI, never accessed, and any
    local copy (e.g. Google Contacts) is deleted."""

    gmail: bool = True
    mail: bool = True  # the other (IMAP/SMTP) email account
    calendar: bool = True
    contacts: bool = True
    whatsapp: bool = True
    calls: bool = True  # phone / FaceTime calls from the Mac
    screen: bool = True
    computer_control: bool = True
    music: bool = True
    memory: bool = True


class GoogleSettings(_Section):
    """Which Google account (email) each service uses; "" = the first account."""

    gmail: str = ""
    calendar: str = ""
    contacts: str = ""
    youtube: str = ""


class MailSettings(_Section):
    """The non-Google email account (IMAP/SMTP)."""

    # Added below emails sent from that account (webmail signatures aren't used by SMTP).
    signature: str = Field(default="", max_length=2000)


class RemoteSettings(_Section):
    """Phone remote on the local network (off until the user turns it on)."""

    enabled: bool = False
    port: int = Field(default=8766, ge=1024, le=65535)


class AppSettings(_Section):
    schema_version: int = SETTINGS_SCHEMA_VERSION
    general: GeneralSettings = Field(default_factory=GeneralSettings)
    voice: VoiceSettings = Field(default_factory=VoiceSettings)
    ai: AISettings = Field(default_factory=AISettings)
    privacy: PrivacySettings = Field(default_factory=PrivacySettings)
    screen: ScreenSettings = Field(default_factory=ScreenSettings)
    features: FeatureSettings = Field(default_factory=FeatureSettings)
    remote: RemoteSettings = Field(default_factory=RemoteSettings)
    google: GoogleSettings = Field(default_factory=GoogleSettings)
    mail: MailSettings = Field(default_factory=MailSettings)
    permissions: PermissionsSettings = Field(default_factory=PermissionsSettings)
    appearance: AppearanceSettings = Field(default_factory=AppearanceSettings)
    recordings: RecordingsSettings = Field(default_factory=RecordingsSettings)
    automations: AutomationSettings = Field(default_factory=AutomationSettings)
    updates: UpdateSettings = Field(default_factory=UpdateSettings)
    advanced: AdvancedSettings = Field(default_factory=AdvancedSettings)
