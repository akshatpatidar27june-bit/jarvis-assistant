from __future__ import annotations

import base64
import json
from email import policy
from email.parser import BytesParser
from types import SimpleNamespace

import httpx

from shilex.app.gateway import CommandGateway
from shilex.config.schema import AppSettings
from shilex.core.events import EventBus
from shilex.integrations.google.auth import SCOPE_GMAIL_COMPOSE, SCOPE_GMAIL_READ
from shilex.integrations.google.gmail import GmailClient
from shilex.local.mail_summary import key_lines


class SampleAccount:
    email = "reviewer@example.org"
    scopes = frozenset({SCOPE_GMAIL_READ, SCOPE_GMAIL_COMPOSE})

    def granted_scopes(self):
        return self.scopes

    async def access_token(self):
        return "test-token"


def fixture_message():
    return {
        "id": "note1",
        "threadId": "thread1",
        "payload": {
            "mimeType": "text/plain",
            "headers": [
                {"name": "To", "value": "Reviewer <reviewer@example.org>"},
                {"name": "From", "value": "Maya <sender@example.org>"},
                {"name": "Reply-To", "value": "Maya <replies@example.org>"},
                {"name": "Subject", "value": "Release review"},
                {"name": "Message-ID", "value": "<note1@example.org>"},
            ],
            "body": {
                "data": base64.urlsafe_b64encode(
                    b"Please review the launch notes by Friday. Could you confirm the checklist?"
                ).decode()
            },
        },
    }


def test_summary_keeps_action_and_skips_quoted_history():
    assert key_lines(
        "Hi there\nWe have a release coming up. Please review the checklist by Friday.\n"
        "> This is a different deadline.\nOn Friday Maya wrote:\nPlease skip this quoted line."
    ) == ["We have a release coming up.", "Please review the checklist by Friday."]


async def test_inbox_summary_and_reply_only_use_gmail_drafts():
    drafts = []

    def server(request):
        assert request.url.host == "gmail.googleapis.com"
        path = request.url.path
        if path.endswith("/messages"):
            return httpx.Response(200, json={"messages": [{"id": "note1"}]})
        if path.endswith("/messages/note1"):
            return httpx.Response(200, json=fixture_message())
        assert request.method == "POST" and path.endswith("/drafts")
        drafts.append(json.loads(request.content)["message"])
        return httpx.Response(200, json={"id": "draft-1"})

    settings = AppSettings()
    account = SampleAccount()
    async with httpx.AsyncClient(transport=httpx.MockTransport(server)) as http:
        gateway = CommandGateway(
            SimpleNamespace(
                settings=SimpleNamespace(current=settings),
                bus=EventBus(),
                google=SimpleNamespace(for_service=lambda _service: account),
                gmail=GmailClient(account, http),
            )
        )
        inbox = await gateway.gmail_inbox("")
        assert inbox["items"][0]["subject"] == "Release review"
        opened = await gateway.mail_open("gmail", "note1", account.email)
        assert opened["key_lines"][0] == "Please review the launch notes by Friday."
        assert opened["reply_to"] == "replies@example.org"
        assert drafts == []
        assert await gateway.gmail_save_reply("note1", "other@example.org", "Hi") != ""
        assert (
            await gateway.gmail_save_reply("note1", account.email, "I can review it today.") == ""
        )
        assert len(drafts) == 1 and drafts[0]["threadId"] == "thread1"
        raw = base64.urlsafe_b64decode(drafts[0]["raw"])
        reply = BytesParser(policy=policy.default).parsebytes(raw)
        assert reply["To"] == "replies@example.org"
        assert reply["Subject"] == "Re: Release review"
        assert reply["In-Reply-To"] == "<note1@example.org>"
        assert reply.get_content().strip() == "I can review it today."
        account.scopes = frozenset({SCOPE_GMAIL_READ})
        assert "draft access" in await gateway.gmail_save_reply("note1", account.email, "Hi")
        settings.features.gmail = False
        assert "error" in await gateway.gmail_inbox("")
