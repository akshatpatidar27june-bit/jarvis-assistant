"""Risk levels, permissions and approval origins — the vocabulary of the safety layer."""

from __future__ import annotations

from enum import IntEnum, StrEnum


class RiskLevel(IntEnum):
    """Ordered: higher means more dangerous. Floors are enforced in PolicyEngine."""

    READ_ONLY = 0  # read calendar, get time, search files
    LOCAL_CHANGE = 1  # open app, change volume — reversible, local
    EXTERNAL_COMMS = 2  # send email/message, create calendar event
    DESTRUCTIVE = 3  # delete, quit app with unsaved work, shutdown
    FINANCIAL = 4  # purchases, payments

    @property
    def label(self) -> str:
        return self.name.replace("_", " ").title()


class Permission(StrEnum):
    """Capabilities a tool needs. OS-gated ones are checked via PermissionProbe."""

    APPS_LAUNCH = "apps.launch"
    APPS_QUIT = "apps.quit"
    AUDIO_VOLUME = "audio.volume"
    MEDIA_CONTROL = "media.control"
    BROWSER_OPEN = "browser.open"
    SYSTEM_INFO = "system.info"
    NETWORK = "network"
    SCREEN_CAPTURE = "os.screen_capture"
    ACCESSIBILITY = "os.accessibility"
    AUTOMATION = "os.automation"


# Permissions that depend on an OS grant (macOS TCC etc.).
OS_GATED: frozenset[Permission] = frozenset({Permission.SCREEN_CAPTURE, Permission.ACCESSIBILITY})


class OriginKind(StrEnum):
    DESKTOP = "desktop"  # a click / key press in the desktop UI
    VOICE = "voice"  # user speech captured after the request was raised
    REMOTE = "remote"  # future: authenticated paired device


def allowed_origins(risk: RiskLevel, hands_free: bool = False) -> frozenset[OriginKind]:
    """Which channels may approve an action of this risk.

    Hands-free mode (for people who can't use a mouse or keyboard) also lets voice
    approve destructive actions, with a stronger spoken check (voice_confirm.py).
    Financial actions always need a deliberate physical action or the paired phone.
    """
    if risk <= RiskLevel.EXTERNAL_COMMS or (hands_free and risk == RiskLevel.DESTRUCTIVE):
        return frozenset({OriginKind.DESKTOP, OriginKind.VOICE, OriginKind.REMOTE})
    return frozenset({OriginKind.DESKTOP, OriginKind.REMOTE})
