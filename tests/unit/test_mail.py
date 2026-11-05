"""IMAP/SMTP account (Hostinger etc.) with fake servers."""

import asyncio
import imaplib
import json
from email.message import EmailMessage

from shilex.credentials.store import CredentialKey, MemoryCredentialStore
from shilex.integrations.mail.accounts import MailAccounts
from shilex.integrations.mail.client import MailAccount
from shilex.integrations.mail.tools import MailConnector, mail_tools
from shilex.safety.risk import OriginKind
from shilex.tools.executor import Deferred, ToolCall
from tests.fakes.tools import make_harness

ACCOUNT = MailAccount("me@hsl.test", "s3cret-pass", "imap.x", 993, "smtp.x", 465, "Harshil")


def raw_mail(sender, subject, body):
    m = EmailMessage()
    m["From"], m["To"], m["Subject"] = sender, "me@hsl.test", subject
    m["Message-ID"] = "<abc@x>"
    m.set_content(body)
    return m.as_bytes()


class FakeImap:
    def __init__(self, store, password="s3cret-pass"):
        self.store, self.password, self.appended, self.literal = store, password, [], None

    def login(self, user, password):
        if password != self.password:
            raise imaplib.IMAP4.error("AUTHENTICATIONFAILED")

    def select(self, box, readonly=False):
        assert readonly, "reading must never change the mailbox"

    def uid(self, cmd, *args):
        if cmd == "SEARCH":
            return "OK", [b" ".join(k.encode() for k in self.store)]
        uid = args[0]
        flags = b"1 (UID " + uid.encode() + b" FLAGS (\\Seen))" if uid == "2" else b"1 (FLAGS ())"
        return "OK", [(flags, self.store[uid])]

    def list(self):
        return "OK", [b'(\\HasNoChildren \\Sent) "." "INBOX.Sent"']

    def append(self, folder, flags, date, data):
        self.appended.append((folder, data))

    def logout(self):
        pass


class FakeSmtp:
    sent: list = []

    def __init__(self, password="s3cret-pass"):
        self.password = password

    def login(self, user, password):
        import smtplib

        if password != self.password:
            raise smtplib.SMTPAuthenticationError(535, b"bad")

    def send_message(self, message):
        FakeSmtp.sent.append(message)

    def quit(self):
        pass


def setup(store=None):
    store = store or {
        "1": raw_mail("Ravi <ravi@hpd.test>", "Prototype demo", "Let's meet Friday."),
        "2": raw_mail("Shop <shop@x.in>", "Your order", "Shipped."),
    }
    imap = FakeImap(store)
    FakeSmtp.sent = []
    creds = MemoryCredentialStore()
    creds.set(CredentialKey.MAIL_ACCOUNT, ACCOUNT.to_json())
    accounts = MailAccounts(creds, lambda h, p: imap, lambda h, p: FakeSmtp())
    return accounts, imap


async def test_inbox_lists_newest_first_without_marking_read():
    client, _ = setup()
    h = make_harness(*mail_tools(client))
    out = await h.executor.execute(ToolCall("mail_search", {}))
    emails = out.result.data["emails"]
    assert [e["subject"] for e in emails] == ["Your order", "Prototype demo"]
    assert emails[1]["unread"] is True and emails[0]["unread"] is False
    assert "Let's meet Friday" in emails[1]["snippet"]


async def test_send_needs_approval_shows_from_and_saves_to_sent():
    client, imap = setup()
    h = make_harness(*mail_tools(client))
    desktop = h.confirmations.mint_resolver(OriginKind.DESKTOP)
    out = await h.executor.execute(
        ToolCall("mail_send", {"to": "ravi@hpd.test", "subject": "Video", "body": "Hi Ravi"})
    )
    assert isinstance(out, Deferred) and FakeSmtp.sent == []
    fields = {f.label: f.value for f in h.confirmations.pending()[0].preview.fields}
    assert fields["From"] == "me@hsl.test" and fields["To"] == "ravi@hpd.test"
    assert desktop.approve(out.confirmation_id).ok
    result = await asyncio.wait_for(out.outcome, 2)
    assert result.ok and FakeSmtp.sent[0]["To"] == "ravi@hpd.test"
    assert FakeSmtp.sent[0]["From"] == "Harshil <me@hsl.test>"
    assert imap.appended and imap.appended[0][0] == '"INBOX.Sent"'


async def test_reply_threads_to_the_original():
    client, _ = setup()
    h = make_harness(*mail_tools(client))
    desktop = h.confirmations.mint_resolver(OriginKind.DESKTOP)
    out = await h.executor.execute(ToolCall("mail_send", {"reply_to_uid": "1", "body": "Sure!"}))
    assert isinstance(out, Deferred)
    assert h.confirmations.pending()[0].preview.title == "Send email to ravi@hpd.test"
    desktop.approve(out.confirmation_id)
    await asyncio.wait_for(out.outcome, 2)
    sent = FakeSmtp.sent[0]
    assert sent["Subject"] == "Re: Prototype demo" and sent["In-Reply-To"] == "<abc@x>"


async def test_connect_checks_login_and_keeps_password_only_in_keychain():
    creds = MemoryCredentialStore()
    imap = FakeImap({})
    card = MailConnector(MailAccounts(creds, lambda h, p: imap, lambda h, p: FakeSmtp()))
    bad = await card.connect(json.dumps({"provider": "hostinger", "email": "me@hsl.test",
                                         "password": "wrong"}))  # fmt: skip
    assert not bad.ok and "rejected" in bad.detail and not creds.exists(CredentialKey.MAIL_ACCOUNT)
    good = await card.connect(json.dumps({"provider": "hostinger", "email": "me@hsl.test",
                                          "password": "s3cret-pass"}))  # fmt: skip
    assert good.ok
    saved = json.loads(creds.get(CredentialKey.MAIL_ACCOUNT))
    assert saved["imap_host"] == "imap.hostinger.com" and saved["smtp_port"] == 465


def test_password_is_redacted_from_logs():
    from shilex.credentials.redaction import SECRETS, redact
    from shilex.integrations.mail.accounts import load_account

    creds = MemoryCredentialStore()
    creds.set(CredentialKey.MAIL_ACCOUNT, ACCOUNT.to_json())
    load_account(creds)
    assert "s3cret-pass" not in redact("login failed for s3cret-pass", SECRETS)


async def test_signature_is_added_and_shown_in_the_approval():
    client, _ = setup()
    h = make_harness(*mail_tools(client, signature=lambda: "Harshil\nH4Harshil"))
    desktop = h.confirmations.mint_resolver(OriginKind.DESKTOP)
    out = await h.executor.execute(
        ToolCall("mail_send", {"to": "ravi@hpd.test", "subject": "Hi", "body": "Hello"})
    )
    message = {f.label: f.value for f in h.confirmations.pending()[0].preview.fields}["Message"]
    assert message == "Hello\n\n-- \nHarshil\nH4Harshil"
    desktop.approve(out.confirmation_id)
    await asyncio.wait_for(out.outcome, 2)
    assert FakeSmtp.sent[0].get_content().rstrip().endswith("H4Harshil")


async def test_several_accounts_ask_which_to_send_from_and_search_tags_each():
    accounts, _ = setup()
    second = MailAccount("hi@studio.in", "s3cret-pass", "imap.y", 993, "smtp.y", 465)
    assert accounts.save(second) and accounts.addresses() == ["me@hsl.test", "hi@studio.in"]
    h = make_harness(*mail_tools(accounts))
    found = await h.executor.execute(ToolCall("mail_search", {}))
    assert {e["account"] for e in found.result.data["emails"]} == {"me@hsl.test", "hi@studio.in"}
    args = {"to": "ravi@hpd.test", "subject": "Hi", "body": "Hello"}
    ask = await h.executor.execute(ToolCall("mail_send", args))
    assert ask.result.error_code == "needs_clarification" and "hi@studio.in" in ask.result.message
    out = await h.executor.execute(ToolCall("mail_send", args | {"account": "hi@studio.in"}))
    fields = {f.label: f.value for f in h.confirmations.pending()[0].preview.fields}
    assert fields["From"] == "hi@studio.in"
    h.confirmations.cancel_all("t")
    await out.outcome


async def test_same_address_replaces_and_remove_frees_the_slot():
    accounts, _ = setup()
    again = MailAccount("ME@hsl.test", "new-pass", "imap.x", 993, "smtp.x", 465)
    assert accounts.save(again) and accounts.addresses() == ["ME@hsl.test"]
    card = MailConnector(accounts)
    assert card.status().accounts == ("ME@hsl.test",)
    await card.remove_account("me@hsl.test")
    assert accounts.addresses() == [] and card.status().state.value == "disconnected"
