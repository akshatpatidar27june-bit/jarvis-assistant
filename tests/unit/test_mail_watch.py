from types import SimpleNamespace

from shilex.app.gateway import CommandGateway
from shilex.app.mail_watch import IMAP_EVERY_S, MailWatch
from shilex.config.schema import AppSettings
from shilex.core.events import EventBus
from shilex.integrations.google.auth import SCOPE_GMAIL
from shilex.integrations.google.gmail import MailSummary as GmailSummary
from shilex.integrations.mail.client import MailAccount, MailClient, MailSummary, webmail_link


class FakeGmail:
    account = "me@gmail.com"
    can_read = True

    def __init__(self):
        self.history = "1"

    async def history_id(self):
        return self.history

    async def unread_count(self):
        return 3

    async def search(self, query, limit):
        return [GmailSummary("g1", "t1", "Ravi <r@x.in>", "Demo", "Sat, 11 Oct 2026 10:00:00 +0530",
                             "", True, True)]  # fmt: skip


class FakeImap:
    address = "info@hsl.test"

    def __init__(self):
        self.calls = 0

    async def unread(self, limit):
        self.calls += 1
        return 2, [MailSummary("7", "Client <c@y.in>", "Invoice",
                               "Sat, 11 Oct 2026 12:00:00 +0530", "", True)]  # fmt: skip


class FakeAccounts:
    def __init__(self):
        self.imap = FakeImap()

    def connected(self):
        return [self.imap]

    def addresses(self):
        return [self.imap.address]


def core(gmail_on=True, mail_on=True):
    bus = EventBus()
    settings = AppSettings()
    settings.features.gmail, settings.features.mail = gmail_on, mail_on
    account = SimpleNamespace(granted_scopes=lambda: frozenset({SCOPE_GMAIL}))
    return SimpleNamespace(
        bus=bus,
        settings=SimpleNamespace(current=settings),
        google=SimpleNamespace(for_service=lambda svc: account),
        gmail=FakeGmail(),
        mail_accounts=FakeAccounts(),
    )


async def test_both_inboxes_merged_newest_first_and_tagged():
    c = core()
    seen = []
    c.bus.subscribe(lambda e: seen.append(e.payload), types={"mail.summary"})
    await MailWatch(c).check(0.0, forced=True)
    summary = seen[-1]
    assert summary.unread == 5 and summary.accounts == ("me@gmail.com", "info@hsl.test")
    assert [(i["account"], i["subject"]) for i in summary.latest] == [
        ("mail:info@hsl.test", "Invoice"),  # 12:00 is newer than 10:00
        ("gmail", "Demo"),
    ]
    assert summary.latest[1]["id"] == "g1" and summary.latest[0]["id"] == "7"


async def test_other_inbox_is_checked_every_two_minutes_and_respects_its_switch():
    c = core()
    watch = MailWatch(c)
    await watch.check(0.0, forced=True)
    await watch.check(30.0, forced=False)
    assert c.mail_accounts.imap.calls == 1
    await watch.check(IMAP_EVERY_S + 1, forced=False)
    assert c.mail_accounts.imap.calls == 2

    off = core(mail_on=False)
    seen = []
    off.bus.subscribe(lambda e: seen.append(e.payload), types={"mail.summary"})
    await MailWatch(off).check(0.0, forced=True)
    assert off.mail_accounts.imap.calls == 0 and seen[-1].accounts == ("me@gmail.com",)


async def test_reply_from_the_dashboard_goes_through_the_assistant(monkeypatch):
    gateway = CommandGateway(SimpleNamespace())
    sent = []

    async def fake_send(text):
        sent.append(text)
        return True

    monkeypatch.setattr(gateway, "send_text", fake_send)
    assert await gateway.mail_reply("mail:info@hsl.test", "7", "Client <c@y.in>", "Invoice")
    assert "reply_to_uid 7" in sent[0] and "Ask me what to say" in sent[0]
    assert "info@hsl.test" in sent[0]


def test_webmail_link_for_known_providers():
    hostinger = MailAccount("a@b.in", "x", "imap.hostinger.com", 993, "smtp.hostinger.com", 465)
    assert webmail_link(MailClient(lambda: hostinger)) == "https://mail.hostinger.com/"
    custom = MailAccount("a@b.in", "x", "imap.example.org", 993, "smtp.example.org", 465)
    assert webmail_link(MailClient(lambda: custom)) == ""
