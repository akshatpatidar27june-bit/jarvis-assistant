"""Recent conversations reach new sessions as background (roadmap item 7)."""

from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from shilex.ai.instructions import build_instructions
from shilex.config.schema import AppSettings
from shilex.storage.database import Database
from shilex.storage.repositories import TranscriptStore

IST = ZoneInfo("Asia/Kolkata")
START = datetime(2026, 10, 13, 16, 24, tzinfo=IST)


async def test_history_is_before_this_start_newest_kept_and_clipped(tmp_path):
    db = Database(tmp_path / "h.db")
    db.open()
    try:
        store = TranscriptStore(db, "usr_1")
        await store.add("user", "old, beyond the window", START - timedelta(days=5))
        await store.add("user", "757 wala number dekho", START - timedelta(hours=2))
        await store.add("assistant", "Didi ka number +919876512345 hai", START - timedelta(hours=2))
        await store.add("notice", "[App notice] ignored", START - timedelta(hours=2))
        await store.add("user", "said after this start", START + timedelta(minutes=1))
        brief = store.recent_brief_sync(START - timedelta(days=3), START)
        assert brief.splitlines() == [
            "[10-13 14:24] User: 757 wala number dekho",
            "[10-13 14:24] You: Didi ka number +919876512345 hai",
        ]
        await store.add("user", "x" * 1000, START - timedelta(hours=1))
        small = store.recent_brief_sync(START - timedelta(days=3), START, budget=280)
        assert small.splitlines() == ["[10-13 15:24] User: " + "x" * 240]  # newest, clipped
    finally:
        db.close()


def test_history_reaches_instructions_as_background_only():
    text = build_instructions(AppSettings(), "macos", history="[10-13 14:24] User: hi")
    assert "Earlier conversations" in text and "Never redo an action" in text
    assert "Earlier conversations" not in build_instructions(AppSettings(), "macos")


async def test_recent_turns_for_the_panel_are_oldest_first(tmp_path):
    db = Database(tmp_path / "p.db")
    db.open()
    try:
        store = TranscriptStore(db, "usr_1")
        await store.add("user", "first", START - timedelta(hours=2))
        await store.add("notice", "skip me", START - timedelta(hours=2))
        await store.add("assistant", "second", START - timedelta(hours=1))
        turns = await store.recent()
        assert [t["text"] for t in turns] == ["first", "second"]
    finally:
        db.close()


async def test_conversation_search_finds_numbers_and_the_reply(tmp_path):
    from shilex.personal.history_tools import history_tools
    from shilex.tools.executor import ToolCall
    from tests.fakes.tools import make_harness

    db = Database(tmp_path / "s.db")
    db.open()
    try:
        store = TranscriptStore(db, "usr_1")
        await store.add("user", "5697 kis number ke beech mein hai?", START - timedelta(hours=3))
        await store.add(
            "assistant", "Didi, Mummy, Zeel aur J. R. Patel", START - timedelta(hours=3, minutes=-1)
        )
        await store.add("user", "weather Mumbai", START - timedelta(hours=2))
        h = make_harness(*history_tools(store, lambda: START))
        out = await h.executor.execute(
            ToolCall("conversation_search", {"query": "5697 wala number"})
        )
        matches = out.result.data["matches"]
        assert matches[0]["who"] == "user" and "Didi, Mummy" in matches[0]["next"]
        none = await h.executor.execute(ToolCall("conversation_search", {"query": "Bangalore"}))
        assert none.result.ok and none.result.data["matches"] == []
    finally:
        db.close()


def test_windows_instructions_describe_windows_not_the_mac():
    text = build_instructions(AppSettings(), "windows")
    assert "iPhone" not in text and "Cmd+Q" not in text and "menu bar" not in text
    assert "near the clock" in text and "calls aren't available on this computer" in text
    assert "iPhone" in build_instructions(AppSettings(), "macos")
