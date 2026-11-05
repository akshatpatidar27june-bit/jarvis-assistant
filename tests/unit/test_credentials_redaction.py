import json
import logging

from shilex.app.logging_setup import JsonFormatter
from shilex.credentials.redaction import SecretRegistry, redact
from shilex.credentials.store import CredentialKey, MemoryCredentialStore

CANARY = "canary-SECRET-value-123456"


def test_memory_store_roundtrip_registers_secret():
    reg = SecretRegistry()
    store = MemoryCredentialStore(reg)
    store.set(CredentialKey.GEMINI_API_KEY, CANARY)
    assert store.exists(CredentialKey.GEMINI_API_KEY)
    assert store.get(CredentialKey.GEMINI_API_KEY) == CANARY
    assert CANARY not in redact(f"key is {CANARY}!", reg)
    store.delete(CredentialKey.GEMINI_API_KEY)
    assert store.get(CredentialKey.GEMINI_API_KEY) is None


def test_pattern_redaction():
    text = (
        "AIzaSyA1234567890abcdefghijklmnopqrstuv user@example.com "
        "Authorization: Bearer abc.def.ghi call +91 98765 43210 token=xyz"
    )
    out = redact(text, SecretRegistry())
    for leaked in ("AIzaSy", "user@example.com", "abc.def.ghi", "98765", "xyz"):
        assert leaked not in out


def test_log_records_are_redacted():
    from shilex.credentials.redaction import SECRETS

    SECRETS.register(CANARY)
    record = logging.LogRecord("t", logging.INFO, __file__, 1, "using %s", (CANARY,), None)
    record.extra_field = CANARY
    line = JsonFormatter().format(record)
    assert CANARY not in line
    assert json.loads(line)["level"] == "INFO"


def test_oauth_redirect_is_redacted():
    line = (
        '"GET /?state=abc123&code=4/0AXlqoi6rEaIrlcBLAWjOdqyJQPRrrxwbbEoPNa3k01'
        '&scope=email HTTP/1.1"'
    )
    out = redact(line, SecretRegistry())
    assert "4/0AXl" not in out and "abc123" not in out and "scope=email" in out


def test_refused_keychain_does_not_stop_startup(monkeypatch):
    import keyring
    import keyring.errors
    import pytest as _pytest

    from shilex.credentials.keyring_store import KeyringCredentialStore
    from shilex.credentials.store import CredentialKey, CredentialStoreError

    def refuse(*_args, **_kwargs):
        raise keyring.errors.KeyringLocked("(-128, 'Keychain Access Denied')")

    monkeypatch.setattr(keyring, "get_password", refuse)
    store = KeyringCredentialStore()
    assert store.exists(CredentialKey.GEMINI_API_KEY) is False  # status checks survive
    assert store.access_refused is True
    with _pytest.raises(CredentialStoreError):
        store.get(CredentialKey.GEMINI_API_KEY)  # real reads still report the problem
