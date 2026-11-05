"""Read-only search of the macOS Contacts app (CNContactStore).

Used as a fallback after JARVIS's own contact list. Nothing is written to
the system address book. First use triggers the macOS Contacts permission
prompt.
"""

from __future__ import annotations

import logging
import threading

from shilex.personal.contacts import Contact, IdentityKind

log = logging.getLogger(__name__)

PERMISSION_WAIT_S = 60.0
MAX_RESULTS = 20


class MacContactsSource:
    name = "Mac Contacts"

    def __init__(self) -> None:
        self._warned = False

    def status(self) -> str:
        import Contacts as C

        value = C.CNContactStore.authorizationStatusForEntityType_(C.CNEntityTypeContacts)
        return {
            C.CNAuthorizationStatusNotDetermined: "not_determined",
            C.CNAuthorizationStatusRestricted: "denied",
            C.CNAuthorizationStatusDenied: "denied",
            C.CNAuthorizationStatusAuthorized: "granted",
        }.get(
            value,
            "granted" if value == getattr(C, "CNAuthorizationStatusLimited", -1) else "denied",
        )

    def _ensure_access(self) -> bool:
        import Contacts as C

        state = self.status()
        if state == "granted":
            return True
        if state == "denied":
            return False
        done = threading.Event()
        result = {"granted": False}

        def callback(granted: bool, error: object) -> None:
            result["granted"] = bool(granted)
            done.set()

        C.CNContactStore.alloc().init().requestAccessForEntityType_completionHandler_(
            C.CNEntityTypeContacts, callback
        )
        done.wait(PERMISSION_WAIT_S)
        return result["granted"]

    def search(self, name: str) -> list[Contact]:
        """Synchronous; call from a worker thread."""
        import Contacts as C

        if not name.strip():
            return []
        if not self._ensure_access():
            if not self._warned:
                log.warning(
                    "mac contacts: access %s (further lookups skipped quietly)", self.status()
                )
                self._warned = True
            return []
        store = C.CNContactStore.alloc().init()
        keys = [
            C.CNContactGivenNameKey,
            C.CNContactFamilyNameKey,
            C.CNContactNicknameKey,
            C.CNContactOrganizationNameKey,
            C.CNContactPhoneNumbersKey,
            C.CNContactEmailAddressesKey,
            C.CNContactIdentifierKey,
        ]
        predicate = C.CNContact.predicateForContactsMatchingName_(name.strip())
        found, error = store.unifiedContactsMatchingPredicate_keysToFetch_error_(
            predicate, keys, None
        )
        if error is not None:
            log.warning("contacts search failed")
            return []
        people = []
        for item in list(found or [])[:MAX_RESULTS]:
            display = " ".join(p for p in (item.givenName(), item.familyName()) if p).strip()
            display = display or item.nickname() or item.organizationName() or ""
            if not display:
                continue
            contact = Contact(id=f"mac:{item.identifier()}", name=str(display))
            if item.nickname():
                contact.aliases.append(str(item.nickname()))
            phones = [str(p.value().stringValue()) for p in item.phoneNumbers() or []]
            emails = [str(e.value()).lower() for e in item.emailAddresses() or []]
            if phones:
                contact.identities[IdentityKind.PHONE] = phones
            if emails:
                contact.identities[IdentityKind.EMAIL] = emails
            people.append(contact)
        log.info("mac contacts: %d match(es)", len(people))
        return people

    def problem(self) -> str:
        """User-facing reason the address book can't be used, or ''."""
        try:
            state = self.status()
        except Exception:
            return "the Contacts app couldn't be read"
        if state == "denied":
            return (
                "access to the Mac Contacts app is turned off (System Settings → Privacy & "
                "Security → Contacts → enable Terminal, then restart JARVIS)"
            )
        return ""
