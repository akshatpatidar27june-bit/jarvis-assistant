"""Feature switches: which groups of tools the user lets the assistant use."""

from __future__ import annotations

from shilex.branding import GOOGLE_SIGN_IN
from shilex.config.schema import FeatureSettings

# Feature -> tool id prefix. Tools outside these groups are always available.
FEATURE_TOOLS: dict[str, str | tuple[str, ...]] = {
    "gmail": "gmail.",
    "mail": "mail.",
    "calendar": ("calendar.", "calendar_link."),
    "contacts": "contacts.",
    "whatsapp": "whatsapp.",
    "calls": "calls.",
    "screen": "screen.",
    "computer_control": "ui.",
    "music": "media.",
    "memory": "memory.",
}


# Tool groups switched by other settings or by what's connected (not the feature switches).
OTHER_TOOLS: dict[str, str | tuple[str, ...]] = {
    "brave_search": "web.",
    # Reading Gmail needs full access (the user's own Google project); sending doesn't.
    "gmail_read": ("gmail.search", "gmail.read", "gmail.create_draft"),
    # With no calendar here (Windows without Google), events open in the browser instead.
    "calendar_api": "calendar.",
    "calendar_link": "calendar_link.",
}


def groups_of(tool_id: str) -> frozenset[str]:
    """Every group a tool belongs to (a Gmail reading tool is in "gmail" and "gmail_read")."""
    groups = {**FEATURE_TOOLS, **OTHER_TOOLS}
    return frozenset(f for f, prefix in groups.items() if tool_id.startswith(prefix))


def feature_of(tool_id: str) -> str | None:
    groups = {**FEATURE_TOOLS, **OTHER_TOOLS}
    return next((f for f, prefix in groups.items() if tool_id.startswith(prefix)), None)


def disabled_features(
    features: FeatureSettings,
    search: str = "off",
    gmail_read: bool = True,
    calendar: bool = True,
    google: bool = GOOGLE_SIGN_IN,
) -> frozenset[str]:
    off = {name for name in FEATURE_TOOLS if not getattr(features, name)}
    if search != "brave":
        off.add("brave_search")  # only offer web_search when Brave is the chosen search
    if not gmail_read:
        off.add("gmail_read")
    off.add("calendar_link" if calendar else "calendar_api")
    if not google:
        off.add("gmail")  # Google sign-in is off: email_compose opens email in the browser
    return frozenset(off)
