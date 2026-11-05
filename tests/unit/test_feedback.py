"""send_feedback: to the team, after approval, from the user's own account."""

from __future__ import annotations

import asyncio
import base64

from shilex.integrations.compose import MAILTO_MAX
from shilex.integrations.feedback import feedback_tools, mailto
from shilex.safety.risk import OriginKind
from shilex.tools.executor import Deferred, ToolCall
from tests.fakes.tools import make_harness

FEEDBACK_EMAIL = "feedback@app.test"  # the real address is set in branding when ready


class FakeGmail:
    def __init__(self, account=""):
        self.account = account
        self.sent: list[str] = []

    async def send(self, raw, thread_id=""):
        self.sent.append(base64.urlsafe_b64decode(raw).decode())
        return "m1"


class FakeMail:
    def __init__(self, address=""):
        self.address = address
        self.sent: list[tuple[str, str, str]] = []

    async def send(self, to, subject, body, reply=None):
        self.sent.append((to, subject, body))


def rig(gmail="", mail="", gmail_on=True):
    g, m, opened = FakeGmail(gmail), FakeMail(mail), []

    async def report():
        return "JARVIS diagnostic report\nGemini ✓ connected"

    async def open_url(url):
        opened.append(url)

    h = make_harness(
        *feedback_tools(
            g,
            lambda: m,
            lambda: gmail_on,
            lambda: True,
            report,
            open_url,  # type: ignore[arg-type]
            FEEDBACK_EMAIL,
        )
    )
    return h, g, m, opened


async def approve(h, args):
    out = await h.executor.execute(ToolCall("send_feedback", args))
    assert isinstance(out, Deferred)
    request = h.confirmations.pending()[0]
    voice = h.confirmations.mint_resolver(OriginKind.VOICE)
    assert voice.approve(out.confirmation_id).ok
    return request, await asyncio.wait_for(out.outcome, 2)


async def test_sent_from_gmail_only_after_approval():
    h, g, m, _ = rig(gmail="me@gmail.com", mail="me@mysite.com")
    out = await h.executor.execute(ToolCall("send_feedback", {"message": "Add WhatsApp calls"}))
    assert isinstance(out, Deferred) and g.sent == []
    h.confirmations.cancel_all("t")
    request, result = await approve(h, {"message": "Add WhatsApp calls please"})
    fields = {f.label: f.value for f in request.preview.fields}
    assert fields["From"] == "me@gmail.com" and fields["To"] == FEEDBACK_EMAIL
    assert result.ok and len(g.sent) == 1 and f"To: {FEEDBACK_EMAIL}" in g.sent[0]
    assert m.sent == []


async def test_other_account_when_gmail_is_off_and_report_only_when_asked():
    h, g, m, _ = rig(gmail="me@gmail.com", mail="me@mysite.com", gmail_on=False)
    _, result = await approve(h, {"message": "Voice change was slow", "include_report": True})
    assert result.ok and g.sent == []
    to, subject, body = m.sent[0]
    assert to == FEEDBACK_EMAIL and "Voice change was slow" in subject
    assert "diagnostic report" in body


async def test_no_account_opens_mail_app_and_says_not_sent():
    h, _g, _m, opened = rig()
    request, result = await approve(h, {"message": "Love it"})
    assert "you press Send" in request.preview.summary
    assert opened and opened[0].startswith(f"mailto:{FEEDBACK_EMAIL}?subject=")
    assert result.ok and "NOT sent yet" in result.message


def test_mailto_is_bounded():
    assert len(mailto("s", "x" * 10_000, FEEDBACK_EMAIL)) < MAILTO_MAX * 3 + 200


def test_no_feedback_address_means_no_feedback_tool():
    async def nothing():
        return ""

    assert (
        feedback_tools(None, lambda: None, lambda: True, lambda: True, nothing, nothing, "") == []
    )  # type: ignore[arg-type]
