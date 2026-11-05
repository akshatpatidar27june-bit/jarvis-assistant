"""'Always allow': the user's standing approval for one kind of screen step in one app.

Like "always allow" in other assistants, but narrow on purpose:
* only screen steps (click, type, key, click on a spot), one app at a time;
* only up to "sends something" (EXTERNAL_COMMS): deletions, purchases and payments
  always ask, whatever the rules say;
* never for browsers, mail and messaging apps, or system and password apps, where
  one rule would cover email to people, banking or security settings;
* only added by the user, answering an approval for that step: a click on "Always
  allow", or saying "always allow" / "hamesha allow karo" (with the same fresh-speech
  checks as a spoken yes). Never by the model. Listed in Settings → Permissions and
  removable there.

A rule is stored as "<tool id>|<app name>", e.g. "ui.type|ChatGPT".
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Any

from shilex.safety.risk import RiskLevel

ALLOWABLE_TOOLS = {
    "ui.click": "clicking",
    "ui.type": "typing and sending",
    "ui.key": "key presses",
    "screen.click": "clicking on the screen",
}
# Apps where one rule would reach other people, money or the system (whole words).
NEVER_APPS = (
    "chrome", "safari", "firefox", "edge", "brave", "arc", "opera", "vivaldi", "browser",
    "mail", "outlook", "gmail", "spark", "thunderbird", "whatsapp", "telegram", "signal",
    "messages", "messenger", "slack", "teams", "discord", "skype", "zoom", "wechat", "line",
    "system settings", "system preferences", "settings", "control panel", "terminal",
    "powershell", "command prompt", "iterm", "keychain", "1password", "bitwarden",
    "lastpass", "dashlane", "passwords", "bank", "pay", "wallet", "app store", "finder",
    "explorer", "jarvis", "shilex",
)  # fmt: skip
MAX_RULES = 100


def rule(tool_id: str, app: str) -> str:
    return f"{tool_id}|{app.strip()}"


def _never(app: str) -> bool:
    name = " ".join(re.findall(r"[a-z0-9]+", app.lower()))
    words = set(name.split())
    return any(f" {n} " in f" {name} " if " " in n else n in words for n in NEVER_APPS)


def offerable(tool_id: str, risk: RiskLevel, app: str) -> bool:
    """May the approval card offer 'Always allow in <app>' for this step?"""
    return (
        tool_id in ALLOWABLE_TOOLS
        and risk <= RiskLevel.EXTERNAL_COMMS
        and bool(app.strip())
        and not _never(app)
    )


def allowed(rules: Iterable[str], tool_id: str, risk: RiskLevel, app: str) -> bool:
    """A standing rule covers this step (checked again here, not only when it was added)."""
    return offerable(tool_id, risk, app) and rule(tool_id, app) in set(rules)


def add_rule(settings: Any, tool_id: str, app: str) -> None:
    """Remember the rule in the settings (a SettingsStore)."""
    entry = rule(tool_id, app)

    def mutate(current: Any) -> None:
        rules = current.permissions.always_allow
        if entry not in rules:
            current.permissions.always_allow = [*rules, entry][-MAX_RULES:]

    settings.update(mutate)


def describe(entry: str) -> tuple[str, str]:
    """("typing and sending", "ChatGPT") for the Settings list."""
    tool_id, _, app = entry.partition("|")
    return ALLOWABLE_TOOLS.get(tool_id, tool_id), app
