"""Simple commands understood on this computer, without any AI (LOC-001).

Whole-utterance grammar only, in English, Hinglish and Hindi:
* "open Notes", "Notes kholo", "नोट्स खोलो", "switch to Chrome"
* "scroll down", "neeche scroll karo", "scroll up a lot"
* "new tab", "next tab", "close tab", "go back", "reload", "copy", "undo"…
* "press escape", "press enter" (Enter still asks for approval, by policy)
* "type …" / "dictate …" / "likho …" / "… type karo": the text is typed literally,
  never read as a command ("write a poem" and "ek email likho" go to the AI).

Anything else, and anything with several steps ("open X and do Y"), is not a
local command: it goes to the cloud assistant, or is reported as unavailable.
The commands only describe a tool call; they run through the normal executor,
so permissions and approvals apply exactly as for the AI's own calls.
"""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass, field
from typing import Any

from shilex.branding import WAKE_WORD_PATTERN


@dataclass(frozen=True)
class LocalCommand:
    tool_id: str
    args: dict[str, Any] = field(default_factory=dict)
    label: str = ""  # what is being done, for the reply ("Opening Notes")


_WAKE = re.compile(rf"^\s*(?:hey\s+|hi\s+|ok\s+)?(?:{WAKE_WORD_PATTERN})[\s,!.।]*", re.I)
_POLITE = re.compile(
    r"^(?:please|plz|zara|jaldi|ek kaam karo)\s+|\s+(?:please|plz|na|naa|jaldi)$", re.I
)
_JOINERS = re.compile(r"\b(?:and|then|after that|aur|phir|fir|uske baad)\b|और|फिर|,", re.I)

_OPEN_VERB = r"(?:open|launch|start)"
_OPEN_HI = (
    r"(?:open\s+)?(?:kholo|khol\s*do|kholdo|khol\s+de|open\s+karo|open\s+kar\s*do|"
    r"chalu\s+karo|start\s+karo|खोलो|खोल\s*दो|ओपन\s+करो|ओपन\s+कर\s*दो|चालू\s+करो)"
)
_SWITCH = r"(?:switch\s+to)"
_SWITCH_HI = r"(?:pe|par|mein)\s+(?:jao|chalo)|पर\s+जाओ|पे\s+जाओ"
# Only explicit dictation verbs: "write a poem" / "ek email likho" are requests for the AI.
_TYPE_VERB = r"(?:type|dictate)"
_TYPE_HI = r"(?:likho|likh\s*do|लिखो|लिख\s*दो)"  # only before the text: "likho …"
_TYPE_HI_AFTER = r"(?:type\s+karo|type\s+kar\s*do|टाइप\s+करो|टाइप\s+कर\s*दो)"
_SCROLL_DOWN = r"(?:down|neeche|niche|नीचे)"
_SCROLL_UP = r"(?:up|upar|uper|ऊपर)"

_KEYS = {
    "escape": "escape", "esc": "escape", "tab": "tab", "enter": "return", "return": "return",
    "space": "space", "up": "up", "down": "down", "left": "left", "right": "right",
    "page up": "pageup", "page down": "pagedown", "home": "home", "end": "end",
    "backspace": "delete", "delete": "delete",
}  # fmt: skip


def _shortcuts(mac: bool) -> dict[str, tuple[str, str]]:
    """Spoken name -> (key combo, label). ``cmd`` becomes Ctrl on Windows."""
    back, forward = ("cmd+[", "cmd+]") if mac else ("alt+left", "alt+right")
    return {
        "new tab": ("cmd+t", "Opening a new tab"),
        "naya tab": ("cmd+t", "Opening a new tab"),
        "close tab": ("cmd+w", "Closing the tab"),
        "tab band karo": ("cmd+w", "Closing the tab"),
        "next tab": ("ctrl+tab", "Next tab"),
        "agla tab": ("ctrl+tab", "Next tab"),
        "previous tab": ("ctrl+shift+tab", "Previous tab"),
        "pichla tab": ("ctrl+shift+tab", "Previous tab"),
        "go back": ("cmd+[" if mac else "alt+left", "Going back"),
        "back": (back, "Going back"),
        "peeche jao": (back, "Going back"),
        "go forward": (forward, "Going forward"),
        "reload": ("cmd+r", "Reloading"),
        "refresh": ("cmd+r", "Reloading"),
        "find": ("cmd+f", "Opening search in this app"),
        "copy": ("cmd+c", "Copying"),
        "paste": ("cmd+v", "Pasting"),
        "undo": ("cmd+z", "Undoing"),
        "select all": ("cmd+a", "Selecting all"),
    }


def _clean(text: str) -> str:
    text = _WAKE.sub("", text.strip())
    text = text.strip(" \t.!?।,")
    for _ in range(2):
        text = _POLITE.sub("", text).strip(" \t.!?।,")
    return text


def parse(text: str, mac: bool = sys.platform == "darwin") -> LocalCommand | None:
    """The local command this whole utterance asks for, or None."""
    said = _clean(text)
    if not said:
        return None
    # Dictation first: everything after "type" is literal text, joiners included.
    typed = re.match(rf"^{_TYPE_VERB}\s+(?P<text>.+)$", said, re.I) or re.match(
        rf"^(?P<text>.+?)\s+{_TYPE_HI_AFTER}$", said, re.I
    )
    if typed is None and (m := re.match(rf"^{_TYPE_HI}\s+(?P<text>.+)$", said, re.I)):
        typed = m
    if typed is not None:
        literal = typed.group("text").strip().strip("\"'“”")
        return LocalCommand("ui.type", {"text": literal, "submit": False}, "Typing")
    if _JOINERS.search(said):
        return None  # several steps: the cloud assistant (or nothing, offline)
    low = said.lower()
    if m := re.match(rf"^(?:{_OPEN_VERB}|{_SWITCH})\s+(?P<app>.+)$", low):
        return _open(said[m.start("app") :])
    if m := re.match(rf"^(?P<app>.+?)\s+(?:{_OPEN_HI}|{_SWITCH_HI})$", said, re.I):
        return _open(m.group("app"))
    if m := re.match(
        rf"^(?:scroll\s+(?P<a>{_SCROLL_DOWN}|{_SCROLL_UP})|(?P<b>{_SCROLL_DOWN}|{_SCROLL_UP})"
        rf"\s+(?:scroll\s+)?(?:karo|kar\s*do|करो|कर\s*दो))(?P<more>\s+(?:a\s+lot|more|zyada|"
        rf"aur|बहुत))?$",
        low,
    ):
        way = m.group("a") or m.group("b")
        direction = "down" if re.fullmatch(_SCROLL_DOWN, way) else "up"
        pages = 3 if m.group("more") else 1
        return LocalCommand("ui.scroll", {"direction": direction, "pages": pages},
                            f"Scrolling {direction}")  # fmt: skip
    if m := re.match(r"^press\s+(?:the\s+)?(?P<key>.+?)(?:\s+key)?$", low):
        key = _KEYS.get(m.group("key").strip())
        return LocalCommand("ui.key", {"combo": key}, f"Pressing {key}") if key else None
    if shortcut := _shortcuts(mac).get(low):
        combo, label = shortcut
        return LocalCommand("ui.key", {"combo": combo}, label)
    return None


def _open(app: str) -> LocalCommand | None:
    name = app.strip(" \t.!?।,\"'")
    if not name or len(name) > 60 or len(name.split()) > 5:
        return None
    return LocalCommand("system.open_application", {"name": name}, f"Opening {name}")
