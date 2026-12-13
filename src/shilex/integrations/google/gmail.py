"""Minimal Gmail REST client (users/me) on top of GoogleAuth."""

from __future__ import annotations

import asyncio
import base64
import html
import logging
import re
from dataclasses import dataclass, field
from email.message import EmailMessage
from email.utils import getaddresses, parseaddr
from html.parser import HTMLParser
from typing import Any

import httpx

from shilex.core.errors import ShilexError
from shilex.integrations.google.auth import (
    SCOPE_GMAIL_COMPOSE,
    SCOPE_GMAIL_READ,
    GoogleAuthError,
    GoogleSession,
    effective_scopes,
)

log = logging.getLogger(__name__)

API = "https://gmail.googleapis.com/gmail/v1/users/me"
MAX_BODY_CHARS = 6000
FETCH_CONCURRENCY = 8


class GmailError(ShilexError):
    code = "gmail"


@dataclass(frozen=True)
class MailSummary:
    id: str
    thread_id: str
    sender: str
    subject: str
    date: str
    snippet: str
    unread: bool
    important: bool


@dataclass(frozen=True)
class MailMessage:
    summary: MailSummary
    to: str
    cc: str
    message_id_header: str
    references: str
    body: str
    reply_to: str = ""


@dataclass
class Correspondent:
    name: str
    email: str
    seen: int = 0
    sources: set[str] = field(default_factory=set)


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in ("script", "style"):
            self._skip += 1
        elif tag in ("br", "p", "div", "li", "tr"):
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style") and self._skip:
            self._skip -= 1

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)


def html_to_text(markup: str) -> str:
    parser = _TextExtractor()
    parser.feed(markup)
    text = html.unescape("".join(parser.parts))
    return re.sub(r"\n\s*\n+", "\n\n", re.sub(r"[ \t]+", " ", text)).strip()


def _b64decode(data: str) -> str:
    padded = data + "=" * (-len(data) % 4)
    return base64.urlsafe_b64decode(padded).decode("utf-8", errors="replace")


def extract_body(payload: dict[str, Any]) -> str:
    plain: list[str] = []
    rich: list[str] = []

    def walk(part: dict[str, Any]) -> None:
        mime = part.get("mimeType", "")
        data = (part.get("body") or {}).get("data")
        if data and mime == "text/plain":
            plain.append(_b64decode(data))
        elif data and mime == "text/html":
            rich.append(html_to_text(_b64decode(data)))
        for child in part.get("parts") or []:
            walk(child)

    walk(payload)
    text = "\n".join(plain) if plain else "\n".join(rich)
    text = text.strip()
    return text[:MAX_BODY_CHARS] + ("…" if len(text) > MAX_BODY_CHARS else "")


def _headers(payload: dict[str, Any]) -> dict[str, str]:
    return {h["name"].lower(): h["value"] for h in payload.get("headers") or []}


def _summary(msg: dict[str, Any]) -> MailSummary:
    headers = _headers(msg.get("payload") or {})
    labels = set(msg.get("labelIds") or [])
    return MailSummary(
        id=msg["id"],
        thread_id=msg.get("threadId", ""),
        sender=headers.get("from", ""),
        subject=headers.get("subject", "(no subject)"),
        date=headers.get("date", ""),
        snippet=html.unescape(msg.get("snippet", "")),
        unread="UNREAD" in labels,
        important="IMPORTANT" in labels,
    )


def build_raw(
    *,
    to: str,
    subject: str,
    body: str,
    in_reply_to: str = "",
    references: str = "",
    sender: str = "",
) -> str:
    message = EmailMessage()
    if to:  # drafts may not have a recipient yet
        message["To"] = to
    message["Subject"] = subject
    if sender:
        message["From"] = sender
    if in_reply_to:
        message["In-Reply-To"] = in_reply_to
        message["References"] = f"{references} {in_reply_to}".strip()
    message.set_content(body)
    return base64.urlsafe_b64encode(message.as_bytes()).decode("ascii")


class GmailClient:
    def __init__(self, auth: GoogleSession, http: httpx.AsyncClient | None = None) -> None:
        self._auth = auth
        self._http = http or httpx.AsyncClient(timeout=20)

    @property
    def account(self) -> str:
        """The Gmail address in use (several Google accounts may be connected)."""
        return self._auth.email or ""

    @property
    def can_read(self) -> bool:
        """Reading, searching and drafts need full Gmail access (own Google project);
        the app's own sign-in only allows sending."""
        return SCOPE_GMAIL_READ in effective_scopes(self._auth.granted_scopes())

    @property
    def can_draft(self) -> bool:
        return SCOPE_GMAIL_COMPOSE in effective_scopes(self._auth.granted_scopes())

    def with_account(self, account: GoogleSession) -> GmailClient:
        """Use the same transport with a single account pinned for the operation."""
        return GmailClient(account, self._http)

    # -- reading -------------------------------------------------------------

    async def search(self, query: str, max_results: int = 10) -> list[MailSummary]:
        data = await self._get("/messages", params={"q": query, "maxResults": max_results})
        ids = [m["id"] for m in data.get("messages") or []]
        messages = await self._fetch_many(ids, ["From", "Subject", "Date"])
        return [_summary(m) for m in messages]

    async def unread_count(self) -> int:
        label = await self._get("/labels/INBOX")
        return int(label.get("messagesUnread", 0))

    async def get_message(self, message_id: str) -> MailMessage:
        return self._to_message(
            await self._get(f"/messages/{message_id}", params={"format": "full"})
        )

    async def get_thread(self, thread_id: str) -> list[MailMessage]:
        data = await self._get(f"/threads/{thread_id}", params={"format": "full"})
        return [self._to_message(m) for m in data.get("messages") or []]

    async def correspondents(self, name: str, limit: int = 30) -> list[Correspondent]:
        """People matching ``name`` among recent senders/recipients."""
        safe = name.replace('"', "")
        data = await self._get(
            "/messages", params={"q": f'from:"{safe}" OR to:"{safe}"', "maxResults": limit}
        )
        found: dict[str, Correspondent] = {}
        needle = name.lower()
        ids = [item["id"] for item in data.get("messages") or []]
        for msg in await self._fetch_many(ids, ["From", "To", "Cc"]):
            headers = _headers(msg.get("payload") or {})
            for source in ("from", "to", "cc"):
                for display, address in getaddresses([headers.get(source, "")]):
                    if not address or (
                        needle not in display.lower() and needle not in address.lower()
                    ):
                        continue
                    entry = found.setdefault(
                        address.lower(), Correspondent(display or address, address)
                    )
                    entry.seen += 1
                    entry.sources.add(source)
        return sorted(found.values(), key=lambda c: c.seen, reverse=True)

    async def _fetch_many(self, ids: list[str], headers: list[str]) -> list[dict[str, Any]]:
        """Fetch message metadata concurrently (bounded), preserving order."""
        gate = asyncio.Semaphore(FETCH_CONCURRENCY)

        async def one(message_id: str) -> dict[str, Any]:
            async with gate:
                return await self._get(
                    f"/messages/{message_id}",
                    params={"format": "metadata", "metadataHeaders": headers},
                )

        return list(await asyncio.gather(*(one(i) for i in ids)))

    # -- writing ---------------------------------------------------------------

    async def create_draft(self, raw: str, thread_id: str = "") -> str:
        message: dict[str, Any] = {"raw": raw}
        if thread_id:
            message["threadId"] = thread_id
        data = await self._post("/drafts", {"message": message})
        return str(data["id"])

    async def send(self, raw: str, thread_id: str = "") -> str:
        message: dict[str, Any] = {"raw": raw}
        if thread_id:
            message["threadId"] = thread_id
        data = await self._post("/messages/send", message)
        return str(data["id"])

    async def is_sent(self, message_id: str) -> bool:
        msg = await self._get(f"/messages/{message_id}", params={"format": "minimal"})
        return "SENT" in (msg.get("labelIds") or [])

    async def history_id(self) -> str:
        """Mailbox change counter: changes whenever mail arrives or labels change."""
        data = await self._get("/profile")
        return str(data.get("historyId", ""))

    async def my_address(self) -> str:
        data = await self._get("/profile")
        return str(data.get("emailAddress", ""))

    # -- http ------------------------------------------------------------------

    async def _get(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        return await self._request("GET", path, params=params)

    async def _post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        return await self._request("POST", path, json=body)

    async def _request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        token = await self._auth.access_token()
        try:
            resp = await self._http.request(
                method, API + path, headers={"Authorization": f"Bearer {token}"}, **kwargs
            )
        except httpx.HTTPError as exc:
            raise GmailError(str(type(exc).__name__), user_message="Couldn't reach Gmail.") from exc
        if resp.status_code == 401:
            raise GoogleAuthError("401", user_message="Google access expired. Reconnect Google.")
        if resp.status_code == 403:
            raise GmailError("403", user_message="Gmail permission missing. Reconnect Google.")
        if resp.status_code == 404:
            raise GmailError("404", user_message="That email wasn't found.")
        if resp.status_code >= 400:
            log.warning("gmail %s %s -> %s", method, path.split("?")[0], resp.status_code)
            raise GmailError(str(resp.status_code), user_message="Gmail returned an error.")
        return resp.json() if resp.content else {}

    @staticmethod
    def _to_message(msg: dict[str, Any]) -> MailMessage:
        payload = msg.get("payload") or {}
        headers = _headers(payload)
        return MailMessage(
            summary=_summary(msg),
            to=headers.get("to", ""),
            cc=headers.get("cc", ""),
            message_id_header=headers.get("message-id", ""),
            references=headers.get("references", ""),
            body=extract_body(payload),
            reply_to=headers.get("reply-to", ""),
        )


def plain_address(value: str) -> str:
    return parseaddr(value)[1]
