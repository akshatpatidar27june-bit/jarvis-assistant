"""IMAP (read) and SMTP (send) for one email account, with TLS only.

Synchronous stdlib protocols run in worker threads. Messages are fetched with
BODY.PEEK so reading never marks mail as read. Sent mail is also appended to
the account's Sent folder (many hosts, Hostinger included, don't do that for
SMTP sends).
"""

from __future__ import annotations

import asyncio
import email
import email.policy
import imaplib
import json
import logging
import re
import smtplib
import ssl
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from email.message import EmailMessage
from email.utils import formatdate, make_msgid, parseaddr
from typing import Any

from shilex.core.errors import ShilexError

log = logging.getLogger(__name__)

TIMEOUT_S = 20
PREVIEW_BYTES = 24_000
_TAGS = re.compile(r"<[^>]+>")
_SPACE = re.compile(r"\s+")

# Server settings by provider (TLS ports). Outlook/Hotmail need Microsoft sign-in
# (OAuth) and are deliberately not offered here.
PROVIDERS: dict[str, tuple[str, int, str, int]] = {
    "hostinger": ("imap.hostinger.com", 993, "smtp.hostinger.com", 465),
    "zoho": ("imap.zoho.in", 993, "smtp.zoho.in", 465),
    "zoho_com": ("imap.zoho.com", 993, "smtp.zoho.com", 465),
    "yahoo": ("imap.mail.yahoo.com", 993, "smtp.mail.yahoo.com", 465),
    "icloud": ("imap.mail.me.com", 993, "smtp.mail.me.com", 587),
}


class MailError(ShilexError):
    pass


@dataclass(frozen=True)
class MailAccount:
    email: str
    password: str
    imap_host: str
    imap_port: int
    smtp_host: str
    smtp_port: int
    name: str = ""

    @classmethod
    def from_json(cls, raw: str) -> MailAccount:
        data = json.loads(raw)
        return cls(**{k: data[k] for k in cls.__dataclass_fields__ if k in data})

    def to_json(self) -> str:
        return json.dumps(asdict(self))


@dataclass(frozen=True)
class MailSummary:
    uid: str
    sender: str
    subject: str
    date: str
    snippet: str
    unread: bool


@dataclass(frozen=True)
class MailText:
    summary: MailSummary
    to: str
    body: str
    message_id: str
    references: str


ImapFactory = Callable[[str, int], Any]
SmtpFactory = Callable[[str, int], Any]


def _imap(host: str, port: int) -> Any:
    return imaplib.IMAP4_SSL(
        host, port, ssl_context=ssl.create_default_context(), timeout=TIMEOUT_S
    )


def _smtp(host: str, port: int) -> Any:
    context = ssl.create_default_context()
    if port == 465:
        return smtplib.SMTP_SSL(host, port, context=context, timeout=TIMEOUT_S)
    server = smtplib.SMTP(host, port, timeout=TIMEOUT_S)
    server.starttls(context=context)  # never send credentials without TLS
    return server


def _text_of(message: email.message.Message) -> str:
    part = (
        message.get_body(preferencelist=("plain", "html")) if hasattr(message, "get_body") else None
    )
    if part is None:
        return ""
    content = part.get_content()
    if part.get_content_type() == "text/html":
        content = _TAGS.sub(" ", content)
    return _SPACE.sub(" ", str(content)).strip()


def _quote(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


class MailClient:
    def __init__(
        self,
        account: Callable[[], MailAccount | None],
        imap_factory: ImapFactory = _imap,
        smtp_factory: SmtpFactory = _smtp,
    ) -> None:
        self._account = account
        self._imap_factory = imap_factory
        self._smtp_factory = smtp_factory

    def account(self) -> MailAccount | None:
        return self._account()

    @property
    def address(self) -> str:
        account = self._account()
        return account.email if account else ""

    # -- public (async) -----------------------------------------------------------

    async def verify(self, account: MailAccount) -> None:
        """Log in to IMAP and SMTP without sending anything."""
        await asyncio.to_thread(self._verify, account)

    async def search(
        self, query: str = "", unread_only: bool = False, limit: int = 8
    ) -> list[MailSummary]:
        return await asyncio.to_thread(self._search, query, unread_only, limit)

    async def unread(self, limit: int = 5) -> tuple[int, list[MailSummary]]:
        """How many unread in the inbox, and the newest few (nothing gets marked read)."""
        return await asyncio.to_thread(self._unread, limit)

    async def read(self, uid: str) -> MailText:
        return await asyncio.to_thread(self._read, uid)

    async def send(self, to: str, subject: str, body: str, reply: MailText | None = None) -> None:
        await asyncio.to_thread(self._send, to, subject, body, reply)

    # -- internals ----------------------------------------------------------------

    def _require(self) -> MailAccount:
        account = self._account()
        if account is None:
            raise MailError("no account", user_message="Connect your email account first.")
        return account

    def _login_imap(self, account: MailAccount) -> Any:
        try:
            imap = self._imap_factory(account.imap_host, account.imap_port)
            imap.login(account.email, account.password)
        except imaplib.IMAP4.error as exc:
            raise MailError(
                "imap login", user_message="The email server rejected the login."
            ) from exc
        except OSError as exc:
            raise MailError(
                type(exc).__name__, user_message="Couldn't reach the email server."
            ) from exc
        return imap

    def _verify(self, account: MailAccount) -> None:
        imap = self._login_imap(account)
        imap.logout()
        try:
            smtp = self._smtp_factory(account.smtp_host, account.smtp_port)
            smtp.login(account.email, account.password)
            smtp.quit()
        except smtplib.SMTPAuthenticationError as exc:
            raise MailError(
                "smtp login", user_message="Sending mail: the server rejected the login."
            ) from exc
        except (OSError, smtplib.SMTPException) as exc:
            raise MailError(
                type(exc).__name__, user_message="Couldn't reach the sending (SMTP) server."
            ) from exc

    def _search(self, query: str, unread_only: bool, limit: int) -> list[MailSummary]:
        imap = self._login_imap(self._require())
        try:
            imap.select("INBOX", readonly=True)
            criteria = ["UNSEEN"] if unread_only else []
            if query.strip():
                if query.isascii():
                    criteria += ["TEXT", _quote(query.strip())]
                else:
                    imap.literal = query.strip().encode("utf-8")
                    criteria = ["CHARSET", "UTF-8", *criteria, "TEXT"]
            status, data = imap.uid("SEARCH", *(criteria or ["ALL"]))
            uids = (data[0] or b"").split() if status == "OK" else []
            return [self._summary(imap, uid.decode()) for uid in reversed(uids[-limit:])]
        finally:
            imap.logout()

    def _unread(self, limit: int) -> tuple[int, list[MailSummary]]:
        imap = self._login_imap(self._require())
        try:
            imap.select("INBOX", readonly=True)
            status, data = imap.uid("SEARCH", "UNSEEN")
            uids = (data[0] or b"").split() if status == "OK" else []
            newest = [self._summary(imap, uid.decode()) for uid in reversed(uids[-limit:])]
            return len(uids), newest
        finally:
            imap.logout()

    def _fetch(self, imap: Any, uid: str, size: int | None) -> tuple[email.message.Message, bool]:
        part = f"BODY.PEEK[]<0.{size}>" if size else "BODY.PEEK[]"
        status, data = imap.uid("FETCH", uid, f"(FLAGS {part})")
        raw = (
            next((item[1] for item in data if isinstance(item, tuple)), b"")
            if status == "OK"
            else b""
        )
        flags = b" ".join(item[0] for item in data if isinstance(item, tuple)) if data else b""
        message = email.message_from_bytes(raw or b"", policy=email.policy.default)
        return message, b"\\Seen" not in flags

    def _summary(self, imap: Any, uid: str) -> MailSummary:
        message, unread = self._fetch(imap, uid, PREVIEW_BYTES)
        return MailSummary(
            uid=uid,
            sender=str(message.get("From", "")),
            subject=str(message.get("Subject", "")),
            date=str(message.get("Date", "")),
            snippet=_text_of(message)[:200],
            unread=unread,
        )

    def _read(self, uid: str) -> MailText:
        imap = self._login_imap(self._require())
        try:
            imap.select("INBOX", readonly=True)
            message, unread = self._fetch(imap, uid, None)
            if not message.keys():
                raise MailError("not found", user_message="That email wasn't found.")
            summary = MailSummary(
                uid=uid,
                sender=str(message.get("From", "")),
                subject=str(message.get("Subject", "")),
                date=str(message.get("Date", "")),
                snippet="",
                unread=unread,
            )
            return MailText(
                summary=summary,
                to=str(message.get("To", "")),
                body=_text_of(message)[:8000],
                message_id=str(message.get("Message-ID", "")),
                references=str(message.get("References", "")),
            )
        finally:
            imap.logout()

    def _send(self, to: str, subject: str, body: str, reply: MailText | None) -> None:
        account = self._require()
        message = EmailMessage()
        message["From"] = f"{account.name} <{account.email}>" if account.name else account.email
        message["To"] = to
        message["Subject"] = subject
        message["Date"] = formatdate(localtime=True)
        message["Message-ID"] = make_msgid(domain=account.email.split("@")[-1])
        if reply is not None and reply.message_id:
            message["In-Reply-To"] = reply.message_id
            message["References"] = f"{reply.references} {reply.message_id}".strip()
        message.set_content(body)
        try:
            smtp = self._smtp_factory(account.smtp_host, account.smtp_port)
            smtp.login(account.email, account.password)
            smtp.send_message(message)
            smtp.quit()
        except smtplib.SMTPRecipientsRefused as exc:
            raise MailError(
                "recipient", user_message=f"The server refused the address {to}."
            ) from exc
        except (OSError, smtplib.SMTPException) as exc:
            raise MailError(type(exc).__name__, user_message="The email couldn't be sent.") from exc
        self._save_sent(account, message)

    def _save_sent(self, account: MailAccount, message: EmailMessage) -> None:
        try:
            imap = self._login_imap(account)
        except MailError:
            log.info("sent, but couldn't open the mailbox to keep a copy")
            return
        try:
            folder = _sent_folder(imap)
            if folder:
                stamp = imaplib.Time2Internaldate(time.time())
                imap.append(folder, "(\\Seen)", stamp, message.as_bytes())
        except Exception:
            log.info("sent, but couldn't save a copy in Sent")
        finally:
            imap.logout()


def _sent_folder(imap: Any) -> str:
    status, folders = imap.list()
    if status != "OK":
        return ""
    names: list[str] = []
    for line in folders or []:
        text = line.decode(errors="replace") if isinstance(line, bytes) else str(line)
        name = text.rsplit(' "', 1)[-1].strip().strip('"') if ' "' in text else text.split()[-1]
        if "\\Sent" in text:
            return f'"{name}"'
        names.append(name)
    for guess in ("INBOX.Sent", "Sent", "Sent Items", "Sent Messages"):
        if guess in names:
            return f'"{guess}"'
    return ""


def plain_address(value: str) -> str:
    return parseaddr(value)[1] or value


_WEBMAIL = {
    "hostinger": "https://mail.hostinger.com/",
    "zoho": "https://mail.zoho.com/",
    "yahoo": "https://mail.yahoo.com/",
    "mail.me.com": "https://www.icloud.com/mail",
}


def webmail_link(client: MailClient) -> str:
    """The provider's webmail page, when known (opened in the browser by the user)."""
    account = client._account()
    host = account.imap_host if account else ""
    return next((url for key, url in _WEBMAIL.items() if key in host), "")
