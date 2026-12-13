"""Commands behind the settings pages and dashboard cards (a mixin of CommandGateway)."""

from __future__ import annotations

import asyncio
from typing import Any

from shilex.ai.events import UserNotice
from shilex.app.core import Core
from shilex.app.remote_service import RemoteService
from shilex.branding import APP_DISPLAY_NAME, FEEDBACK_EMAIL
from shilex.core.errors import ShilexError
from shilex.credentials.store import CredentialKey
from shilex.integrations.feedback import mailto
from shilex.integrations.google.gmail import GmailClient, build_raw
from shilex.integrations.mail.client import webmail_link
from shilex.local.mail_summary import key_lines, reply_recipient, reply_subject, starter_reply
from shilex.local.runner import LocalCommands
from shilex.personal.contact_directory import ContactsChanged, add_nickname, directory
from shilex.personal.memory import Category, looks_secret
from shilex.safety.standing import add_rule, offerable


class PageCommands:
    _core: Core
    remote: RemoteService | None
    _local_commands: LocalCommands | None = None

    def local_commands(self) -> LocalCommands:
        """Simple commands without AI, through the normal executor (local/)."""
        if self._local_commands is None:
            self._local_commands = LocalCommands(self._core.executor, self._core.bus)
        return self._local_commands

    async def send_text(self, text: str) -> bool:
        raise NotImplementedError

    # -- memory (user-facing, transparent) --------------------------------------

    async def memory_list(self, query: str = "") -> list[dict[str, Any]]:
        store = self._core.memory
        items = await store.search(query, limit=50) if query.strip() else await store.all()
        return [m.to_dict() for m in items]

    async def memory_add(self, content: str, category: str, pinned: bool) -> str | None:
        if not content.strip():
            return "Write something to remember."
        if looks_secret(content):
            return "Memory can't hold passwords, codes, keys or card numbers."
        await self._core.memory.save(content, Category(category), pinned)
        return None

    async def memory_update(
        self, memory_id: str, content: str, category: str, pinned: bool
    ) -> str | None:
        if looks_secret(content):
            return "Memory can't hold passwords, codes, keys or card numbers."
        await self._core.memory.update(
            memory_id, content=content, category=Category(category), pinned=pinned
        )
        return None

    async def memory_delete(self, memory_id: str) -> None:
        await self._core.memory.delete(memory_id)

    async def report_problem(self, report_text: str) -> None:
        """Mail app with a problem report to the team; the user writes and sends it."""
        if not FEEDBACK_EMAIL:
            self._core.bus.publish(UserNotice(
                level="info", code="feedback_unset",
                message="Problem reports aren't set up yet. Use “Copy report” and send it to "
                "whoever gave you the app.",
            ))  # fmt: skip
            return
        body = f"What went wrong (please describe):\n\n\n---\n{report_text}"
        await self._core.platform.urls.open(mailto(f"{APP_DISPLAY_NAME} problem report", body))

    async def history_forget(self) -> None:
        """Delete the saved conversation history (new sessions start without it)."""
        await self._core.transcripts.prune(0, self._core.clock.now())

    # -- routines ----------------------------------------------------------------------

    async def routines_list(self) -> list[dict[str, Any]]:
        return [r.to_dict() for r in await self._core.routines.all()]

    async def routine_save(
        self, routine_id: str, name: str, steps: str, phrases: str
    ) -> str | None:
        """From the Settings page: one step per line, phrases separated by commas."""
        try:
            await self._core.routines.save(
                name,
                steps.splitlines(),
                [p for p in phrases.split(",")],
                routine_id=routine_id or None,
            )
        except ValueError:
            return "Give the routine a name and at least one step."
        return None

    async def routine_delete(self, routine_id: str) -> None:
        await self._core.routines.delete(routine_id)

    # -- dashboard mail ----------------------------------------------------------------

    def _gmail_workspace(self, expected: str = "") -> GmailClient:
        core = self._core
        account = core.google.for_service("gmail")
        if not core.settings.current.features.gmail or account is None:
            raise ShilexError("gmail unavailable", user_message="Connect and enable Gmail first.")
        client = core.gmail.with_account(account)
        if expected and client.account.casefold() != expected.casefold():
            raise ShilexError(
                "account changed", user_message="The Gmail account changed. Reopen the message."
            )
        if not client.can_read:
            raise ShilexError(
                "gmail read missing", user_message="Reconnect Google to grant Gmail read access."
            )
        return client

    async def gmail_inbox(self, query: str) -> dict[str, Any]:
        try:
            client = self._gmail_workspace()
            messages = await client.search(query.strip()[:256] or "in:inbox", 12)
            return {
                "address": client.account,
                "items": [
                    {
                        "id": item.id,
                        "sender": item.sender,
                        "subject": item.subject,
                        "date": item.date,
                    }
                    for item in messages
                ],
            }
        except ShilexError as exc:
            return {"error": exc.user_message}

    async def gmail_save_reply(self, item_id: str, address: str, body: str) -> str:
        body = body.strip()
        if not body or len(body) > 12_000:
            return "Enter a reply of up to 12,000 characters."
        try:
            client = self._gmail_workspace(address)
            if not client.can_draft:
                return "Reconnect Google to grant Gmail draft access."
            message = await client.get_message(item_id)
            _, recipient = reply_recipient(message)
            if not recipient:
                return "This message doesn't have one clear reply address. Open it in Gmail."
            subject = reply_subject(message)
            raw = build_raw(
                to=recipient,
                subject=subject,
                body=body,
                in_reply_to=message.message_id_header,
                references=message.references,
            )
            await client.create_draft(raw, message.summary.thread_id)
        except ShilexError as exc:
            return exc.user_message
        except (TypeError, ValueError):
            return "This message has invalid reply headers. Open it in Gmail."
        self._core.bus.publish(
            UserNotice(level="info", code="gmail_draft", message="Reply saved to Gmail Drafts.")
        )
        return ""

    async def mail_open(self, account: str, item_id: str, address: str = "") -> dict[str, Any]:
        """One email in full, for the dashboard (reading doesn't mark it as read)."""
        core = self._core
        try:
            if account == "gmail":
                client = self._gmail_workspace(address)
                m = await client.get_message(item_id)
                s = m.summary
                link = f"https://mail.google.com/mail/?authuser={client.account}#all/{s.thread_id}"
                name, recipient = reply_recipient(m)
                opened = _opened(account, item_id, client.account, s.sender, m.to, s.date,
                                 s.subject, m.body, link)  # fmt: skip
                return opened | {
                    "key_lines": key_lines(m.body),
                    "reply_to": recipient,
                    "reply_subject": reply_subject(m),
                    "reply_body": starter_reply(
                        name, core.settings.current.general.user_display_name
                    ),
                    "can_draft": client.can_draft and bool(recipient),
                }
            mail_client = core.mail_accounts.find(account.removeprefix("mail:"))
            if mail_client is None:
                return {"ok": False, "error": "That email account isn't connected any more."}
            mail = await mail_client.read(item_id)
            s2 = mail.summary
            return _opened(account, item_id, mail_client.address, s2.sender, mail.to,
                           s2.date, s2.subject, mail.body, webmail_link(mail_client))  # fmt: skip
        except ShilexError as exc:
            return {"ok": False, "error": exc.user_message}

    async def mail_reply(self, account: str, item_id: str, sender: str, subject: str) -> bool:
        """Hand the reply to the assistant: it asks what to say and the send is approved."""
        if account == "gmail":
            return False  # Gmail messages use the local draft editor.
        which = f"my email account {account.removeprefix('mail:')}"
        return await self.send_text(
            f"Help me reply to the email from {sender} about “{subject}” ({which}, "
            f"reply_to_uid {item_id}). Ask me what to say if I haven't told you."
        )

    # -- Google accounts --------------------------------------------------------------

    async def google_accounts(self) -> dict[str, Any]:
        core = self._core
        await core.google.load_emails()
        chosen = core.settings.current.google.model_dump()

        def using(svc: str) -> str:
            account = core.google.for_service(svc)
            return account.email or "" if account is not None else ""

        return {
            "emails": core.google.emails(),
            "services": {
                svc: {"chosen": chosen[svc], "using": using(svc)}
                for svc in ("gmail", "calendar", "contacts", "youtube")
            },
        }

    async def google_remove_account(self, email: str) -> None:
        core = self._core
        await core.google.remove(email)

        def forget(settings: Any) -> None:
            for svc in ("gmail", "calendar", "contacts", "youtube"):
                if getattr(settings.google, svc) == email:
                    setattr(settings.google, svc, "")

        core.settings.update(forget)
        core.connectors.notify_changed("google")

    # -- phone remote ---------------------------------------------------------------

    async def remote_overview(self) -> dict[str, Any]:
        if self.remote is None:
            return {"enabled": False, "running": False, "connected": 0, "devices": []}
        return await self.remote.overview()

    async def remote_pairing(self) -> dict[str, Any] | None:
        if self.remote is None or not self.remote.server.running:
            return None
        return await self.remote.pairing_info()

    async def remote_remove(self, device_id: str) -> None:
        if self.remote is not None:
            await self.remote.remove(device_id)

    # -- first-run setup & permissions -------------------------------------------

    async def setup_overview(self) -> dict[str, Any]:
        core = self._core
        guide = core.platform.guide
        items = await asyncio.to_thread(guide.items) if guide is not None else []
        return {
            "needed": not core.settings.current.general.setup_done,
            "gemini": core.credentials.exists(CredentialKey.GEMINI_API_KEY),
            "google": core.google.any_connected(),
            "permissions": [
                {"id": i.id, "label": i.label, "why": i.why, "state": i.state, "note": i.note}
                for i in items
            ],
        }

    async def permission_request(self, permission_id: str) -> None:
        guide = self._core.platform.guide
        if guide is not None:
            await asyncio.to_thread(guide.request, permission_id)

    # -- "Always allow" (safety/standing.py) ----------------------------------------

    async def approve_always(self, request_id: str) -> bool:
        """The user clicked "Always allow in <app>": remember the rule, then approve.
        (Saying "always allow" works too: safety/voice_confirm.py. The model can't.)"""
        core = self._core
        pending = core.confirmations.get(request_id)
        if pending is None or not offerable(pending.tool_id, pending.risk, pending.allow_scope):
            return False
        add_rule(core.settings, pending.tool_id, pending.allow_scope)
        return core.desktop_resolver.approve(request_id).ok

    async def connector_cancel(self, connector_id: str) -> None:
        """Stop a connect that waits on the browser (e.g. Google sign-in)."""
        cancel = getattr(self._core.connectors.get(connector_id), "cancel", None)
        if cancel is not None:
            cancel()

    async def always_allow_remove(self, entry: str) -> None:
        def mutate(settings: Any) -> None:
            rules = settings.permissions.always_allow
            settings.permissions.always_allow = [r for r in rules if r != entry]

        self._core.settings.update(mutate)

    async def setup_finish(self) -> None:
        def mutate(settings: Any) -> None:
            settings.general.setup_done = True

        self._core.settings.update(mutate)

    # -- contacts -------------------------------------------------------------

    async def contacts_overview(self, query: str = "") -> dict[str, Any]:
        core = self._core
        mirror = core.contacts_sync
        enabled = core.settings.current.features.contacts
        items = (
            await directory(core.contacts, mirror.all(), core.contact_usage, query)
            if enabled
            else []
        )
        return {
            "enabled": enabled,
            "items": items,
            "google_total": len(mirror.all()),
            "synced_at": mirror.synced_at,
            "problem": mirror.problem(),
            "google_connected": core.google.any_connected(),
        }

    async def contacts_sync_now(self) -> None:
        self._core.contacts_sync.request_sync()

    async def contacts_add_nickname(self, contact_id: str, nickname: str) -> str | None:
        core = self._core
        error = await add_nickname(core.contacts, core.contacts_sync.all(), contact_id, nickname)
        if error is None:
            core.bus.publish(ContactsChanged())
        return error

    async def contacts_remove_nickname(self, contact_id: str, nickname: str) -> None:
        await self._core.contacts.remove_alias(contact_id, nickname)
        self._core.bus.publish(ContactsChanged())


def _opened(account: str, item_id: str, address: str, sender: str, to: str, date: str,
            subject: str, body: str, link: str) -> dict[str, Any]:  # fmt: skip
    return {"ok": True, "account": account, "id": item_id, "address": address, "from": sender,
            "to": to, "date": date, "subject": subject, "body": body, "link": link}  # fmt: skip
