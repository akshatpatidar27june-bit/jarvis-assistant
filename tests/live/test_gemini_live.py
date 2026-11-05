"""Real Gemini Live round trip. Opt-in:

SHILEX_LIVE_GEMINI_KEY=... uv run pytest -m live tests/live
"""

import asyncio
import os

import pytest

from shilex.ai.provider import AudioOut, SessionConfig, ToolCallRequested, TurnComplete
from shilex.ai.providers.gemini_live.provider import GeminiLiveProvider
from shilex.config.schema import AISettings
from shilex.tools.builtin import builtin_tools
from shilex.tools.registry import ToolRegistry


def _key() -> str | None:
    env = os.environ.get("SHILEX_LIVE_GEMINI_KEY")
    if env:
        return env
    try:
        from shilex.credentials.keyring_store import KeyringCredentialStore
        from shilex.credentials.store import CredentialKey

        return KeyringCredentialStore().get(CredentialKey.GEMINI_API_KEY)
    except Exception:
        return None


KEY = _key()
pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(not KEY, reason="no Gemini key saved in the app or SHILEX_LIVE_GEMINI_KEY"),
]
MODEL = os.environ.get("SHILEX_LIVE_MODEL", AISettings().model)


async def test_health_check():
    report = await GeminiLiveProvider(lambda: KEY).health_check(MODEL)
    assert report.ok, report.detail


async def test_tool_call_round_trip():
    registry = ToolRegistry()
    for spec in builtin_tools():
        registry.register(spec)
    provider = GeminiLiveProvider(lambda: KEY)
    await provider.connect(
        SessionConfig(
            model=MODEL,
            system_instruction="You are a test assistant. Always use tools when relevant.",
            tools=registry.model_declarations(),
            web_search=False,
        )
    )
    try:
        await provider.send_text("Call get_current_datetime and tell me today's weekday.")
        saw_tool = saw_audio = False
        async with asyncio.timeout(45):
            async for event in provider.events():
                if isinstance(event, ToolCallRequested):
                    assert event.name == "get_current_datetime"
                    saw_tool = True
                    await provider.send_tool_result(
                        event.call_id, event.name, {"ok": True, "data": {"weekday": "Tuesday"}}
                    )
                elif isinstance(event, AudioOut):
                    saw_audio = True
                elif isinstance(event, TurnComplete) and saw_tool and saw_audio:
                    break
        assert saw_tool and saw_audio
    finally:
        await provider.disconnect()
