"""The AI router: the best connected AI for each job, with fake Claude/OpenAI/Gemini APIs."""

from __future__ import annotations

import json

import httpx

from shilex.config.schema import AppSettings
from shilex.credentials.store import CredentialKey, MemoryCredentialStore
from shilex.integrations.other_ai.client import OtherAI
from shilex.integrations.other_ai.router import AIRouter
from shilex.integrations.other_ai.tools import OtherAIConnector, best_ai_tools
from shilex.tools.executor import ToolCall
from tests.fakes.tools import make_harness

KEYS = {"claude": "sk-ant-test-0123456789abcdef", "openai": "sk-proj-test-0123456789abcdef",
        "gemini": "AIza-test-0123456789abcdef"}  # fmt: skip
CLAUDE_MODELS = {"data": [{"id": "claude-opus-5-5"}, {"id": "claude-sonnet-5-5"},
                          {"id": "claude-haiku-5-5"}]}  # fmt: skip
OPENAI_MODELS = {"data": [{"id": "gpt-5-mini", "created": 9}, {"id": "gpt-5", "created": 8},
                          {"id": "gpt-realtime", "created": 10}]}  # fmt: skip
GEMINI_MODELS = {"models": [
    {"name": f"models/{m}", "supportedGenerationMethods": ["generateContent"]}
    for m in ("gemini-2.5-pro", "gemini-pro-latest", "gemini-flash-latest",
              "gemini-flash-lite-latest", "gemini-3-pro-image", "gemini-3.1-pro-preview")
]}  # fmt: skip


class FakeAPIs:
    def __init__(self, failing=(), reject_web=False):
        self.failing, self.reject_web = set(failing), reject_web
        self.asked: list[tuple[str, dict]] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        provider = "claude" if "anthropic" in url else "openai" if "openai" in url else "gemini"
        if request.method == "GET":
            data = {"claude": CLAUDE_MODELS, "openai": OPENAI_MODELS, "gemini": GEMINI_MODELS}
            return httpx.Response(200, json=data[provider])
        body = json.loads(request.content)
        self.asked.append((provider, body))
        if provider in self.failing:
            return httpx.Response(429, json={})
        if self.reject_web and "tools" in body:
            return httpx.Response(400, json={})
        text = f"{provider} answer"
        if provider == "claude":
            return httpx.Response(200, json={"content": [{"type": "text", "text": text}]})
        if provider == "gemini":
            return httpx.Response(
                200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]}
            )
        return httpx.Response(200, json={"output": [{"type": "message", "content": [
            {"type": "output_text", "text": text}]}]})  # fmt: skip


def setup(connected, apis=None, guide=None, tmp_path=None):
    apis = apis or FakeAPIs()
    http = httpx.AsyncClient(transport=httpx.MockTransport(apis.handler))
    ais = {name: OtherAI(name, (lambda k=key: k), http) for name, key in KEYS.items()}

    def guide_handler(request):
        return httpx.Response(200, json=guide) if guide else httpx.Response(404)

    cache = tmp_path / "guide.json" if tmp_path else None
    guide_http = httpx.AsyncClient(transport=httpx.MockTransport(guide_handler))
    router = AIRouter(ais, lambda name: name in connected, cache, guide_http)
    return router, apis


async def test_gemini_text_models_listed_best_first_without_media_models():
    router, _ = setup({"gemini"})
    ids = await router._ais["gemini"].list_models()
    assert ids[:2] == ["gemini-pro-latest", "gemini-flash-latest"] or ids[0] == "gemini-pro-latest"
    assert "gemini-3-pro-image" not in ids


async def test_choice_follows_what_is_connected():
    only_gemini, _ = setup({"gemini"})
    assert (await only_gemini.candidates("legal"))[0].model == "gemini-pro-latest"
    assert (await only_gemini.candidates("summarize"))[0].model == "gemini-flash-latest"
    with_openai, _ = setup({"gemini", "openai"})
    assert (await with_openai.candidates("legal"))[0].model == "gpt-5"  # not the mini
    everything, _ = setup({"gemini", "openai", "claude"})
    assert (await everything.candidates("legal"))[0].model == "claude-opus-5-5"
    assert (await everything.candidates("research"))[0].model == "gpt-5"
    named = (await everything.candidates("legal", prefer="gemini"))[0]
    assert named.provider == "gemini" and "asked for" in named.reason


async def test_falls_back_when_the_best_one_fails_and_adds_care_rules():
    router, apis = setup({"gemini", "claude"}, FakeAPIs(failing={"claude"}))
    answer = await router.run("Draft a legal notice for unpaid rent", "legal", web=False)
    assert answer.provider == "gemini" and answer.text == "gemini answer"
    assert "lawyer" in answer.caveat
    assert [p for p, _ in apis.asked] == ["claude", "gemini"]
    assert "India" in apis.asked[0][1]["system"]  # the legal care rule reaches the model
    medical = await router.run("Fever for 3 days", "medical", web=False)
    assert "108" in medical.caveat


async def test_newer_guide_from_the_website_is_used_and_cached(tmp_path):
    guide = {"kinds": {"legal": ["gemini:pro"], "bogus": ["x:y"], "writing": [42]}}
    router, _ = setup({"gemini", "claude"}, guide=guide, tmp_path=tmp_path)
    await router.refresh_guide()
    assert (await router.candidates("legal"))[0].provider == "gemini"
    assert (await router.candidates("writing"))[0].provider == "claude"  # bad entry: default
    again, _ = setup({"gemini", "claude"}, tmp_path=tmp_path)  # offline next start: cached
    assert (await again.candidates("legal"))[0].provider == "gemini"


async def test_tool_says_which_ai_and_puts_long_drafts_in_the_conversation():
    shown: list[str] = []
    long_text = "Notice " * 200

    class LongAPIs(FakeAPIs):
        def handler(self, request):
            resp = super().handler(request)
            if request.method == "POST":
                return httpx.Response(200, json={"content": [{"type": "text", "text": long_text}]})
            return resp

    router, _ = setup({"claude"}, LongAPIs())
    h = make_harness(*best_ai_tools(router, shown.append))
    out = await h.executor.execute(
        ToolCall("use_best_ai", {"task": "Draft a legal notice", "kind": "legal"})
    )
    assert out.result.ok and "Claude" in out.result.message and "lawyer" in out.result.message
    assert shown and shown[0].startswith("[Claude · claude-opus-5-5]") and "lawyer" in shown[0]


async def test_connect_checks_key_saves_it_in_keychain_and_records_the_model():
    creds, settings = MemoryCredentialStore(), AppSettings()

    def update(mutate):
        mutate(settings)
        return settings

    router, _ = setup({"claude"})
    card = OtherAIConnector(router._ais["claude"], creds, lambda: settings, update)
    assert not (await card.connect("short")).ok
    outcome = await card.connect(KEYS["claude"])
    assert outcome.ok and "claude-sonnet-5-5" in outcome.detail
    assert creds.get(CredentialKey.ANTHROPIC_API_KEY) == KEYS["claude"]
    assert card.status().detail == "Model: claude-sonnet-5-5"


async def test_free_gemini_key_without_pro_quota_falls_back_to_flash_and_remembers():
    class NoProQuota(FakeAPIs):
        def handler(self, request):
            if request.method == "POST" and "pro" in str(request.url):
                self.asked.append(("gemini-pro", {}))
                return httpx.Response(429, json={})
            return super().handler(request)

    apis = NoProQuota()
    router, _ = setup({"gemini"}, apis)
    answer = await router.run("Draft a notice", "legal", web=False)
    assert answer.model == "gemini-flash-latest" and answer.text == "gemini answer"
    assert (await router.candidates("legal"))[0].model == "gemini-flash-latest"  # learned


async def test_busy_gemini_is_skipped_for_a_while_on_screen_steps(monkeypatch):
    """The real run: Gemini Flash answered 503 or nothing, every step waited for it."""

    from shilex.integrations.other_ai import router as router_module

    class BusyGemini(FakeAPIs):
        def handler(self, request):
            if request.method == "POST" and "generativelanguage" in str(request.url):
                self.asked.append(("gemini", {}))
                return httpx.Response(503, json={})
            return super().handler(request)

    monkeypatch.setattr(router_module.asyncio, "sleep", _no_sleep)  # skip the 2 s retry pause
    apis = BusyGemini()
    router, _ = setup({"gemini", "claude"}, apis)
    first = await router.run("next step?", "computer", web=False)
    second = await router.run("next step?", "computer", web=False)
    assert first.provider == second.provider == "claude"
    assert [p for p, _ in apis.asked].count("gemini") == 2  # one try + one retry, then skipped


async def test_a_screen_step_waits_at_most_15_seconds_per_model(monkeypatch):
    import asyncio

    from shilex.integrations.other_ai import router as router_module

    monkeypatch.setitem(router_module.STEP_TIMEOUT_S, "computer", 0.05)
    router, apis = setup({"gemini", "claude"})
    real_ask = router._ais["gemini"].ask

    async def hangs(*args, **kwargs):
        await asyncio.sleep(10)
        return await real_ask(*args, **kwargs)

    router._ais["gemini"].ask = hangs  # type: ignore[method-assign]
    answer = await asyncio.wait_for(router.run("next step?", "computer", web=False), 2)
    assert answer.provider == "claude"


async def _no_sleep(_seconds):
    return None
