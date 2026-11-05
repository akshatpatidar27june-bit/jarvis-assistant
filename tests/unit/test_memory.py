from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from shilex.ai.instructions import build_instructions
from shilex.config.schema import AppSettings
from shilex.core.clock import FakeClock
from shilex.personal.memory import Category, MemoryStore, looks_secret
from shilex.personal.memory_tools import memory_tools
from shilex.storage.database import Database
from shilex.tools.executor import ToolCall
from tests.fakes.tools import make_harness


@pytest.fixture
async def store(tmp_path):
    db = Database(tmp_path / "m.db")
    db.open()
    clock = FakeClock(datetime(2026, 10, 6, 20, 0, tzinfo=ZoneInfo("Asia/Kolkata")))
    yield MemoryStore(db, "usr_1", clock)
    db.close()


async def test_save_search_dedupe_and_hard_delete(store):
    edit, created = await store.save("User edits videos in the mornings", Category.ROUTINE)
    assert created
    await store.save("User's sister Riya lives in Pune", Category.PERSON)
    await store.save("मुझे अदरक वाली चाय पसंद है", Category.PREFERENCE)
    again, created = await store.save("User edits videos in the mornings.")
    assert not created and again.id == edit.id and len(await store.all()) == 3

    assert (await store.search("when do I edit videos?"))[0].id == edit.id
    assert (await store.search("Riya kahan rehti hai"))[0].category is Category.PERSON
    assert "चाय" in (await store.search("चाय"))[0].content
    assert await store.search("completely unrelated quantum") == []

    assert await store.delete(edit.id)
    assert await store.search("edit videos") == []  # gone from the index too


async def test_update_reindexes(store):
    m, _ = await store.save("User likes cricket")
    await store.update(m.id, content="User likes football")
    assert await store.search("cricket") == []
    assert (await store.search("football"))[0].id == m.id


async def test_pinned_preferences_go_into_instructions(store):
    await store.save("Keep spoken replies under two sentences", Category.PREFERENCE, pinned=True)
    await store.save("User has a dog named Bruno")
    brief = store.pinned_brief_sync()
    assert "two sentences" in brief and "Bruno" not in brief
    text = build_instructions(AppSettings(), "macos", brief)
    assert "Standing preferences" in text and "two sentences" in text
    assert "Standing preferences" not in build_instructions(AppSettings(), "macos")


def test_secret_detection():
    for secret in (
        "my gmail password is hunter2",
        "OTP 482913",
        "card 4111 1111 1111 1111",
        "key AIzaSyA1234567890abcdefghijk",
    ):
        assert looks_secret(secret), secret
    assert not looks_secret("User prefers Hinglish replies")


async def test_tools(store):
    h = make_harness(*memory_tools(store))

    async def call(name, args):
        return (await h.executor.execute(ToolCall(name, args))).result

    assert (
        await call("memory_remember", {"content": "User's bank PIN is 1234"})
    ).error_code == "refused"
    assert await store.all() == []
    assert (await call("memory_remember", {"content": "User prefers tea over coffee"})).ok
    assert (await call("memory_remember", {"content": "User prefers working late at night"})).ok
    recall = await call("memory_recall", {"query": "tea or coffee?"})
    assert recall.data["memories"][0]["content"] == "User prefers tea over coffee"
    assert (await store.all())[-1].use_count in (0, 1)
    assert (await call("memory_forget", {"query": "prefers"})).error_code == "ambiguous"
    assert (await call("memory_forget", {"query": "tea"})).ok
    assert len(await store.all()) == 1


def test_instructions_forbid_premature_success_claims():
    text = build_instructions(AppSettings(), "macos")
    assert "Never say a message was sent" in text
    assert "not in\n  WhatsApp" in text or "not in WhatsApp" in text
    assert 'never call them "user"' in text
