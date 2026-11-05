"""In-memory fake of the Gmail REST endpoints used by GmailClient."""

from __future__ import annotations

import base64
import json
import re
from email import message_from_bytes

import httpx

from shilex.credentials.store import MemoryCredentialStore
from shilex.integrations.google.auth import SCOPE_GMAIL, SCOPE_GMAIL_SEND, GoogleAuth
from shilex.integrations.google.gmail import GmailClient


def b64(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode()).decode().rstrip("=")


def msg(mid, sender, subject, body, *, to="me@example.com", thread="t1", labels=("INBOX", "UNREAD"),
        html=False, msgid=None):  # fmt: skip
    mime = "text/html" if html else "text/plain"
    return {
        "id": mid, "threadId": thread, "labelIds": list(labels), "snippet": body[:40],
        "payload": {
            "mimeType": "multipart/alternative",
            "headers": [
                {"name": "From", "value": sender}, {"name": "To", "value": to},
                {"name": "Subject", "value": subject}, {"name": "Date", "value": "Tue, 6 Oct 2026"},
                {"name": "Message-ID", "value": msgid or f"<{mid}@mail>"},
            ],
            "parts": [{"mimeType": mime, "body": {"data": b64(body)}}],
        },
    }  # fmt: skip


class FakeGmail:
    def __init__(self, messages):
        self.messages = {m["id"]: m for m in messages}
        self.sent: list[dict] = []
        self.drafts: list[dict] = []
        self.requests: list[httpx.Request] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        path = request.url.path.split("/users/me")[1]
        q = request.url.params.get("q", "")
        if path == "/messages" and request.method == "GET":
            names = [n.lower() for n in re.findall(r'(?:from|to):"([^"]+)"', q)]
            ids = [
                m
                for m in self.messages
                if not names or any(n in json.dumps(self.messages[m]).lower() for n in names)
            ]
            if "is:unread" in q:
                ids = [i for i in ids if "UNREAD" in self.messages[i]["labelIds"]]
            return httpx.Response(200, json={"messages": [{"id": i} for i in ids]})
        if path.startswith("/messages/") and request.method == "GET":
            mid = path.rsplit("/", 1)[1]
            if mid in self.messages:
                return httpx.Response(200, json=self.messages[mid])
            return httpx.Response(404)
        if path.startswith("/threads/"):
            tid = path.rsplit("/", 1)[1]
            return httpx.Response(
                200, json={"messages": [m for m in self.messages.values() if m["threadId"] == tid]}
            )
        if path == "/labels/INBOX":
            unread = sum("UNREAD" in m["labelIds"] for m in self.messages.values())
            return httpx.Response(200, json={"messagesUnread": unread})
        if path == "/messages/send":
            body = json.loads(request.content)
            parsed = message_from_bytes(base64.urlsafe_b64decode(body["raw"]))
            self.sent.append({"raw": parsed, "threadId": body.get("threadId", "")})
            sid = f"sent{len(self.sent)}"
            self.messages[sid] = {
                "id": sid,
                "threadId": body.get("threadId") or sid,
                "labelIds": ["SENT"],
                "payload": {},
            }
            return httpx.Response(200, json={"id": sid})
        if path == "/drafts":
            self.drafts.append(json.loads(request.content))
            return httpx.Response(200, json={"id": f"d{len(self.drafts)}"})
        return httpx.Response(404)


class FakeAuth(GoogleAuth):
    def __init__(self, can_read: bool = True):
        super().__init__(MemoryCredentialStore())
        self._scopes = frozenset({SCOPE_GMAIL if can_read else SCOPE_GMAIL_SEND})

    def granted_scopes(self) -> frozenset[str]:
        return self._scopes

    async def access_token(self) -> str:
        return "ya29.test"


def make_client(messages, can_read: bool = True) -> tuple[GmailClient, FakeGmail]:
    fake = FakeGmail(messages)
    client = GmailClient(
        FakeAuth(can_read), httpx.AsyncClient(transport=httpx.MockTransport(fake.handler))
    )
    return client, fake
