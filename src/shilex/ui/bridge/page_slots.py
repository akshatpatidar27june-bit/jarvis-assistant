"""QML slots for the settings pages and dashboard cards (a mixin of CoreBridge)."""

from __future__ import annotations

from collections.abc import Callable, Coroutine
from typing import TYPE_CHECKING, Any, TypeVar

from PySide6.QtCore import Slot

if TYPE_CHECKING:
    from shilex.app.gateway import CommandGateway
    from shilex.ui.viewmodels.conversation import NoticeViewModel, TranscriptModel
    from shilex.ui.viewmodels.mail import OpenMailViewModel
    from shilex.ui.viewmodels.pages import (
        ContactsViewModel,
        GoogleAccountsViewModel,
        MemoryViewModel,
        RemoteViewModel,
        RoutinesViewModel,
        SetupViewModel,
    )

T = TypeVar("T")


class PageSlots:
    notices: NoticeViewModel
    transcript: TranscriptModel
    memory: MemoryViewModel
    contacts: ContactsViewModel
    routines: RoutinesViewModel
    openMail: OpenMailViewModel
    googleAccounts: GoogleAccountsViewModel
    remote: RemoteViewModel
    setup: SetupViewModel

    if TYPE_CHECKING:

        def _call(
            self,
            command: Callable[[CommandGateway], Coroutine[Any, Any, T]],
            on_done: Callable[[T], None] | None = None,
            on_error: Callable[[str], None] | None = None,
        ) -> None: ...

    @Slot(str)
    def refreshMemory(self, query: str) -> None:
        self._call(
            lambda g: g.memory_list(query), lambda items: self.memory.set_items(query, items)
        )

    def _memory_result(self, error: str | None) -> None:
        self.memory.set_error(error or "")
        if error:
            self.notices.post("warning", error)

    @Slot(str, str, bool)
    def addMemory(self, content: str, category: str, pinned: bool) -> None:
        self._call(lambda g: g.memory_add(content, category, pinned), self._memory_result)

    @Slot(str, str, str, bool)
    def updateMemory(self, memory_id: str, content: str, category: str, pinned: bool) -> None:
        self._call(
            lambda g: g.memory_update(memory_id, content, category, pinned), self._memory_result
        )

    @Slot(str)
    def deleteMemory(self, memory_id: str) -> None:
        self._call(lambda g: g.memory_delete(memory_id))

    @Slot(str)
    def approveAlways(self, request_id: str) -> None:
        """Approval card: "Always allow in <app>" (a click; never voice)."""
        self._call(lambda g: g.approve_always(request_id))

    @Slot(str)
    def connectorCancel(self, connector_id: str) -> None:
        self._call(lambda g: g.connector_cancel(connector_id))

    @Slot(str)
    def removeAlwaysAllow(self, entry: str) -> None:
        self._call(lambda g: g.always_allow_remove(entry))

    @Slot(str)
    def reportProblem(self, report_text: str) -> None:
        self._call(lambda g: g.report_problem(report_text))

    @Slot()
    def forgetHistory(self) -> None:
        def done(_result: None) -> None:
            self.transcript.clear()
            self.notices.post("info", "Conversation history deleted.")

        self._call(lambda g: g.history_forget(), done)

    @Slot(str)
    def refreshContacts(self, query: str) -> None:
        self._call(
            lambda g: g.contacts_overview(query),
            lambda overview: self.contacts.set_overview(query, overview),
        )

    @Slot()
    def syncContacts(self) -> None:
        self._call(lambda g: g.contacts_sync_now())
        self.notices.post("info", "Syncing Google Contacts…")

    @Slot(str, str)
    def addNickname(self, contact_id: str, nickname: str) -> None:
        def done(error: str | None) -> None:
            self.notices.post("warning" if error else "info", error or f"Saved “{nickname}”.")

        self._call(lambda g: g.contacts_add_nickname(contact_id, nickname), done)

    @Slot(str, str)
    def removeNickname(self, contact_id: str, nickname: str) -> None:
        self._call(lambda g: g.contacts_remove_nickname(contact_id, nickname))

    @Slot()
    def refreshRoutines(self) -> None:
        self._call(lambda g: g.routines_list(), self.routines.set_items)

    @Slot(str, str, str, str)
    def saveRoutine(self, routine_id: str, name: str, steps: str, phrases: str) -> None:
        def done(error: str | None) -> None:
            if error:
                self.routines.set_error(error)
            else:
                self.notices.post("info", f"Saved the “{name.strip()}” routine.")
                self.refreshRoutines()

        self._call(lambda g: g.routine_save(routine_id, name, steps, phrases), done)

    @Slot(str)
    def deleteRoutine(self, routine_id: str) -> None:
        self._call(lambda g: g.routine_delete(routine_id), lambda _r: self.refreshRoutines())

    @Slot(str)
    def searchGmail(self, query: str) -> None:
        if self.openMail.property("inboxLoading"):
            return
        self.openMail.start_inbox()
        self._call(
            lambda g: g.gmail_inbox(query),
            self.openMail.set_inbox,
            on_error=lambda error: self.openMail.set_inbox({"error": error}),
        )

    @Slot(str, str, str)
    def saveGmailReply(self, item_id: str, address: str, body: str) -> None:
        if self.openMail.start_draft():
            self._call(
                lambda g: g.gmail_save_reply(item_id, address, body),
                self.openMail.finish_draft,
                on_error=self.openMail.finish_draft,
            )

    @Slot(str, str)
    @Slot(str, str, str)
    def showMail(self, account: str, item_id: str, address: str = "") -> None:
        self.openMail.start()
        self._call(
            lambda g: g.mail_open(account, item_id, address),
            self.openMail.set_mail,
            on_error=lambda error: self.openMail.set_mail({"error": error}),
        )

    @Slot()
    def closeMail(self) -> None:
        self.openMail.clear()

    @Slot(str, str, str, str)
    def replyMail(self, account: str, item_id: str, sender: str, subject: str) -> None:
        self.openMail.clear()
        self._call(lambda g: g.mail_reply(account, item_id, sender, subject))

    @Slot()
    def refreshGoogleAccounts(self) -> None:
        self._call(lambda g: g.google_accounts(), self.googleAccounts.set_overview)

    @Slot(str)
    def removeGoogleAccount(self, email: str) -> None:
        self._call(
            lambda g: g.google_remove_account(email), lambda _r: self.refreshGoogleAccounts()
        )

    @Slot()
    def refreshRemote(self) -> None:
        self._call(lambda g: g.remote_overview(), self.remote.set_overview)

    @Slot()
    def pairPhone(self) -> None:
        self._call(lambda g: g.remote_pairing(), self.remote.set_pairing)

    @Slot()
    def closePairing(self) -> None:
        self.remote.clear_pairing()

    @Slot(str)
    def removePhone(self, device_id: str) -> None:
        self._call(lambda g: g.remote_remove(device_id), lambda _r: self.refreshRemote())

    @Slot()
    def refreshSetup(self) -> None:
        self._call(lambda g: g.setup_overview(), self.setup.set_overview)

    @Slot(str)
    def requestPermission(self, permission_id: str) -> None:
        self._call(lambda g: g.permission_request(permission_id), lambda _r: self.refreshSetup())

    @Slot()
    def finishSetup(self) -> None:
        self._call(lambda g: g.setup_finish(), lambda _r: self.refreshSetup())
