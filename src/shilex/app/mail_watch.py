"""Dashboard mail: the newest unread mail from Gmail and the other email account.

Gmail is checked cheaply every 30 s (its history id changes when mail arrives);
the IMAP account every 2 minutes (each check is a login). Both feed one list,
newest first, each item tagged with its account so it can be opened.
"""

from __future__ import annotations

import logging
from email.utils import parsedate_to_datetime
from typing import TYPE_CHECKING, Any, ClassVar

from shilex.core.events import EventPayload

if TYPE_CHECKING:
    from shilex.app.core import Core

log = logging.getLogger(__name__)

IMAP_EVERY_S = 120.0
SHOWN = 6


class MailSummaryUpdated(EventPayload):
    event_type: ClassVar[str] = "mail.summary"

    connected: bool
    unread: int = 0
    # Newest unread first: {account, id, thread, from, subject, important, new, ts}.
    latest: tuple[dict[str, object], ...] = ()
    accounts: tuple[str, ...] = ()  # addresses being shown


def _when(date: str) -> float:
    try:
        return parsedate_to_datetime(date).timestamp()
    except (TypeError, ValueError, IndexError):
        return 0.0


def _name(sender: str) -> str:
    return sender.split("<")[0].strip().strip('"') or sender


class MailWatch:
    def __init__(self, core: Core) -> None:
        self._core = core
        self._gmail: tuple[int, list[dict[str, Any]]] | None = None
        self._other: tuple[int, list[dict[str, Any]]] | None = None
        self._history = ""
        self._seen: set[str] | None = None
        self._next_imap = 0.0

    async def check(self, now: float, forced: bool) -> None:
        changed = await self._check_gmail(forced)
        changed = await self._check_other(now, forced) or changed
        if changed or forced:
            self._publish()

    def _gmail_ready(self) -> bool:
        from shilex.integrations.google.auth import SCOPE_GMAIL

        account = self._core.google.for_service("gmail")
        return (
            self._core.settings.current.features.gmail
            and account is not None
            and SCOPE_GMAIL in account.granted_scopes()
        )

    async def _check_gmail(self, forced: bool) -> bool:
        if not self._gmail_ready():
            changed = self._gmail is not None
            self._gmail, self._history, self._seen = None, "", None
            return changed
        gmail = self._core.gmail
        try:
            history = await gmail.history_id()
            if not forced and history == self._history:
                return False
            unread = await gmail.unread_count()
            latest = await gmail.search("in:inbox is:unread", 5)
        except Exception as exc:
            # e.g. "ConnectError" right after the Mac wakes up; retried next round
            log.warning("mail check failed: %s %s", type(exc).__name__, exc)
            return False
        self._history = history
        items = [
            {
                "account": "gmail",
                "address": gmail.account,
                "id": m.id,
                "thread": m.thread_id,
                "from": _name(m.sender),
                "subject": m.subject,
                "important": m.important,
                # Highlight mail that arrived since the previous refresh.
                "new": self._seen is not None and m.id not in self._seen,
                "ts": _when(m.date),
            }
            for m in latest
        ]
        self._seen = {m.id for m in latest} | (self._seen or set())
        self._gmail = (unread, items)
        return True

    async def _check_other(self, now: float, forced: bool) -> bool:
        clients = self._core.mail_accounts.connected()
        if not (self._core.settings.current.features.mail and clients):
            changed = self._other is not None
            self._other = None
            return changed
        if not forced and now < self._next_imap:
            return False
        self._next_imap = now + IMAP_EVERY_S
        previous = {(i["address"], i["id"]) for i in self._other[1]} if self._other else None
        total, items = 0, []
        for client in clients:
            try:
                unread, latest = await client.unread(5)
            except Exception as exc:
                log.warning("email check failed (%s): %s", client.address, type(exc).__name__)
                continue
            total += unread
            items += [
                {
                    "account": f"mail:{client.address}",
                    "address": client.address,
                    "id": m.uid,
                    "thread": "",
                    "from": _name(m.sender),
                    "subject": m.subject,
                    "important": False,
                    "new": previous is not None and (client.address, m.uid) not in previous,
                    "ts": _when(m.date),
                }
                for m in latest
            ]
        self._other = (total, items)
        return True

    def _accounts(self) -> list[str]:
        gmail = self._core.gmail.account
        shown = [gmail] if self._gmail is not None and gmail else []
        return shown + (self._core.mail_accounts.addresses() if self._other is not None else [])

    def _publish(self) -> None:
        parts = [p for p in (self._gmail, self._other) if p is not None]
        items = sorted((i for _, part in parts for i in part), key=lambda i: -float(i["ts"]))
        self._core.bus.publish(
            MailSummaryUpdated(
                connected=bool(parts),
                unread=sum(count for count, _ in parts),
                latest=tuple(items[:SHOWN]),
                accounts=tuple(self._accounts()),
            )
        )
