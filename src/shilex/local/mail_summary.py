"""Extract important sentences and prepare an editable on-device reply."""

from __future__ import annotations

import re
from email.utils import getaddresses

from shilex.integrations.google.gmail import MailMessage

_QUOTED = re.compile(r"^On .+wrote:$|^[- ]*Original Message[- ]*$", re.IGNORECASE)
_ACTION = re.compile(r"\b(?:please|could you|can you|need|deadline|due|by|confirm|send)\b", re.I)
_TIMING = re.compile(
    r"\b(?:tomorrow|today|monday|tuesday|wednesday|thursday|friday|\d{1,2}:\d{2})\b", re.I
)
_ADDRESS = re.compile(r"[^@\s<>]+@[^@\s<>]+\.[^@\s<>]+")


def key_lines(body: str) -> list[str]:
    lines = []
    for line in body.splitlines():
        line = line.strip()
        if _QUOTED.fullmatch(line) or line == "--":
            break
        if line and not line.startswith(">"):
            lines.append(line)
    sentences = [
        sentence.strip()
        for sentence in re.split(r"(?<=[.!?।])\s+|\n", "\n".join(lines))
        if len(sentence.strip()) >= 14
    ]
    unique = list(dict.fromkeys(sentences))
    priority = sorted(
        range(len(unique)),
        key=lambda i: (
            bool(_ACTION.search(unique[i]))
            + bool(_TIMING.search(unique[i]))
            + unique[i].endswith("?"),
            -i,
        ),
        reverse=True,
    )
    return [
        unique[i][:237] + "…" if len(unique[i]) > 240 else unique[i] for i in sorted(priority[:3])
    ]


def reply_recipient(message: MailMessage) -> tuple[str, str]:
    """Require exactly one valid Reply-To (or From) for this reply workflow."""
    values = getaddresses([message.reply_to or message.summary.sender])
    if len(values) != 1 or not _ADDRESS.fullmatch(values[0][1]):
        return "", ""
    name, address = values[0]
    return " ".join(name.split())[:80], address


def reply_subject(message: MailMessage) -> str:
    subject = " ".join(message.summary.subject.split()) or "(no subject)"
    return subject if re.match(r"^re:\s*", subject, re.I) else f"Re: {subject}"


def starter_reply(name: str, signature: str) -> str:
    signoff = "Thanks,"
    if signature.strip():
        signoff += "\n" + signature.strip()
    return (
        f"Hi {name or 'there'},\n\nThanks for your email. I've received your message.\n\n{signoff}"
    )
