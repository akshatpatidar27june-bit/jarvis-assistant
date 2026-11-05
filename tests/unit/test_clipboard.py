"""Clipboard helper: only on request, never secrets, and a real round trip on macOS/Windows."""

from __future__ import annotations

import sys

import pytest

from shilex.app.quick_actions import QUICK_ACTIONS
from shilex.platform import clipboard
from shilex.tools.builtin.clipboard import clipboard_tools, looks_secret
from shilex.tools.executor import ToolCall
from tests.fakes.tools import make_harness


@pytest.mark.parametrize(
    "secret",
    [
        "AIzaSyA1234567890abcdefghijklmnopqrstuv",
        "sk-proj-abcdefghijklmnop1234567890",
        "ghp_abcdefghijklmnopqrstuvwxyz123456",
        "password: Hunter2!",
        "482913",  # a one-time code
        "Tr0ub4dor&3xyz",  # a generated password
        "Xk9mPq2rT",  # one mixed-case word with digits: treated as a password, to be safe
        "-----BEGIN OPENSSH PRIVATE KEY-----\nabc",
    ],
)
def test_secrets_are_recognised(secret):
    assert looks_secret(secret)


@pytest.mark.parametrize(
    "text",
    [
        "Kal meeting 5 baje hai, please confirm.",
        "https://h4harshill.github.io/jarvis/?ref=Video2",
        "rahul.patel@example.com",
        "नमस्ते, आप कैसे हैं?",
        "invoice2026",  # one word, but not password-like (no mixed case or symbols)
        "The quick brown fox jumps over the lazy dog.",
    ],
)
def test_ordinary_text_is_not_a_secret(text):
    assert not looks_secret(text)


@pytest.fixture
def fake_clipboard(monkeypatch):
    box = {"text": ""}
    monkeypatch.setattr(clipboard, "get_text", lambda: box["text"])
    monkeypatch.setattr(clipboard, "set_text", lambda text: box.__setitem__("text", text))
    return box


async def test_read_and_copy_through_the_tools(fake_clipboard):
    h = make_harness(*clipboard_tools())
    fake_clipboard["text"] = "Kal milte hain"
    read = await h.executor.execute(ToolCall("clipboard_read", {}))
    assert read.result.ok and read.result.message == "Kal milte hain"
    copied = await h.executor.execute(ToolCall("clipboard_copy", {"text": "See you tomorrow"}))
    assert copied.result.ok and fake_clipboard["text"] == "See you tomorrow"
    fake_clipboard["text"] = "AIzaSyA1234567890abcdefghijklmnopqrstuv"
    refused = await h.executor.execute(ToolCall("clipboard_read", {}))
    assert not refused.result.ok and "AIza" not in refused.result.message
    fake_clipboard["text"] = "   "
    empty = await h.executor.execute(ToolCall("clipboard_read", {}))
    assert not empty.result.ok and "no text" in empty.result.message


def test_clipboard_quick_actions_ask_the_assistant():
    clip = [a for a in QUICK_ACTIONS if a.id.startswith("clip_")]
    assert len(clip) == 4 and all(a.prompt and "clipboard_read" in a.prompt for a in clip)
    assert all(not a.prompt for a in QUICK_ACTIONS if not a.id.startswith("clip_"))


@pytest.mark.skipif(sys.platform not in ("darwin", "win32"), reason="real system clipboard")
def test_real_clipboard_round_trip_keeps_unicode_and_restores_the_users_clipboard():
    saved = clipboard.get_text()
    try:
        clipboard.set_text("JARVIS test: नमस्ते 👍")
        assert clipboard.get_text() == "JARVIS test: नमस्ते 👍"
    finally:
        clipboard.set_text(saved)
    assert clipboard.get_text() == saved
