"""Adding the Gemini key: a slow connection keeps it, a wrong key or a locked vault says why."""

from __future__ import annotations

from shilex.ai.events import ConnState
from shilex.ai.provider import HealthReport
from shilex.credentials.store import CredentialKey, CredentialStoreError, MemoryCredentialStore
from shilex.integrations.gemini.connector import KEYCHAIN_REFUSED, GeminiConnector

KEY = "AIzaSyA1234567890abcdefghijklmnopqrstuv"


def connector(report: HealthReport, store=None):
    store = store or MemoryCredentialStore()
    changed: list[bool] = []

    async def check() -> HealthReport:
        return report

    gemini = GeminiConnector(store, check, lambda: ConnState.STANDBY, lambda: changed.append(True))
    return gemini, store, changed


async def test_a_good_key_is_saved():
    gemini, store, changed = connector(HealthReport(True, "reachable", 300))
    assert (await gemini.connect(KEY)).ok and store.get(CredentialKey.GEMINI_API_KEY) == KEY
    assert changed == [True]


async def test_no_internet_keeps_the_key_and_says_so():
    gemini, store, changed = connector(HealthReport(False, "Gemini did not respond (timeout)"))
    outcome = await gemini.connect(KEY)
    assert outcome.ok and "couldn't check it yet" in outcome.detail
    assert store.get(CredentialKey.GEMINI_API_KEY) == KEY and changed == [True]


async def test_a_wrong_key_is_refused_and_the_old_one_kept():
    gemini, store, changed = connector(
        HealthReport(False, "Gemini rejected the API key.", needs_user_action=True)
    )
    store.set(CredentialKey.GEMINI_API_KEY, "AIzaSyOLDoldOLDoldOLDoldOLDoldOLDold00")
    outcome = await gemini.connect(KEY)
    assert not outcome.ok and "rejected" in outcome.detail and changed == []
    assert store.get(CredentialKey.GEMINI_API_KEY).startswith("AIzaSyOLD")


async def test_a_locked_password_store_is_explained():
    class Locked(MemoryCredentialStore):
        def set(self, key, value):
            raise CredentialStoreError("vault write failed: KeyringError")

    gemini, _, _ = connector(HealthReport(True, "reachable"), Locked())
    outcome = await gemini.connect(KEY)
    assert not outcome.ok and outcome.detail == KEYCHAIN_REFUSED
