"""Text answers from Claude, OpenAI or Gemini (text models) with the user's own keys.

The live voice stays on Gemini Live; these are used when a task needs a stronger
writer or researcher (see router.py). Only the task text is sent. Web search is
asked for when wanted and dropped automatically if the account or model lacks it.
Model lists come from each account at run time, so new models appear by themselves.
"""

from __future__ import annotations

import base64
import logging
import re
from collections.abc import Callable
from typing import Any

import httpx

from shilex.core.errors import ShilexError

log = logging.getLogger(__name__)

ANTHROPIC = "https://api.anthropic.com/v1"
OPENAI = "https://api.openai.com/v1"
GEMINI = "https://generativelanguage.googleapis.com/v1beta"
MAX_TOKENS = 1500
TIMEOUT_S = 60  # per model; the router moves on to the next one
SYSTEM = (
    "You help a voice assistant answer its user. Answer accurately and concisely in plain "
    "text (no markdown tables). Say when you're unsure. Cite sources briefly when you searched."
)
CLAUDE_WEB_SEARCH = {"type": "web_search_20250305", "name": "web_search", "max_uses": 5}
LABELS = {"claude": "Claude", "openai": "OpenAI", "gemini": "Gemini"}
# Model ids that aren't general text/chat models.
_NOT_TEXT = (
    "audio", "realtime", "search", "tts", "transcribe", "image", "embedding", "moderation",
    "live", "lyria", "nano-banana", "veo", "imagen", "computer-use", "customtools",
    "deep-research", "antigravity", "learnlm", "gemma", "robotics",
)  # fmt: skip


class OtherAIError(ShilexError):
    code = "other_ai"


def has_word(model_id: str, word: str) -> bool:
    """'mini' in gpt-5-mini but not in gemini-pro (whole parts of the id only)."""
    return word in re.split(r"[-_.:/]", model_id)


def _version(model_id: str) -> tuple[float, ...]:
    """Numbers in a model id, for 'newest first' ordering (gemini-3.1-pro > gemini-2.5-pro)."""
    return tuple(float(n) for n in re.findall(r"\d+(?:\.\d+)?", model_id)[:3])


class OtherAI:
    """One provider ("claude", "openai" or "gemini") with a key getter."""

    def __init__(
        self, provider: str, key: Callable[[], str | None], http: httpx.AsyncClient | None = None
    ) -> None:
        self.provider = provider
        self._key = key
        self._http = http or httpx.AsyncClient(timeout=TIMEOUT_S)

    @property
    def label(self) -> str:
        return LABELS.get(self.provider, self.provider)

    def _headers(self, key: str) -> dict[str, str]:
        if self.provider == "claude":
            return {"x-api-key": key, "anthropic-version": "2023-06-01"}
        if self.provider == "gemini":
            return {"x-goog-api-key": key}
        return {"Authorization": f"Bearer {key}"}

    async def _request(self, method: str, url: str, key: str, **kw: Any) -> dict[str, Any]:
        try:
            resp = await self._http.request(method, url, headers=self._headers(key), **kw)
        except httpx.HTTPError as exc:
            raise OtherAIError(
                type(exc).__name__, user_message=f"Couldn't reach {self.label}."
            ) from None
        if resp.status_code in (401, 403):
            raise OtherAIError("auth", user_message=f"{self.label} didn't accept the API key.")
        if resp.status_code == 429:
            raise OtherAIError("quota", user_message=f"{self.label}: rate limit or credit used up.")
        if resp.status_code >= 400:
            raise OtherAIError(
                f"http {resp.status_code}", user_message=f"{self.label} returned an error."
            )
        data: dict[str, Any] = resp.json()
        return data

    async def list_models(self, key: str | None = None) -> list[str]:
        """Text models on this account, newest / best first."""
        key = key or self._key() or ""
        if not key:
            raise OtherAIError("no key", user_message=f"Add a {self.label} API key first.")
        if self.provider == "gemini":
            data = await self._request("GET", f"{GEMINI}/models", key, params={"pageSize": 200})
            ids = [
                str(m.get("name", "")).removeprefix("models/")
                for m in data.get("models") or []
                if "generateContent" in (m.get("supportedGenerationMethods") or [])
            ]
            # "-latest" aliases follow Google's current models; then newest versions.
            ids.sort(key=lambda i: ("latest" in i, "preview" not in i, _version(i)), reverse=True)
        else:
            base = ANTHROPIC if self.provider == "claude" else OPENAI
            models = (await self._request("GET", f"{base}/models", key)).get("data") or []
            if self.provider == "openai":  # unordered: newest first by creation time
                models = sorted(models, key=lambda m: int(m.get("created", 0)), reverse=True)
                models = [m for m in models if str(m.get("id", "")).startswith(("gpt-", "o"))]
            ids = [str(m.get("id", "")) for m in models]  # Anthropic lists newest first
        return [i for i in ids if i and not any(word in i for word in _NOT_TEXT)]

    async def pick_model(self, key: str | None = None) -> str:
        """A good general model on this account (also proves the key works)."""
        ids = await self.list_models(key)
        family = {"claude": "sonnet", "openai": "gpt-", "gemini": "pro"}[self.provider]
        small = ("mini", "nano", "lite")
        full = [i for i in ids if family in i and not any(has_word(i, s) for s in small)]
        return full[0] if full else (ids[0] if ids else "")

    async def ask(
        self,
        question: str,
        model: str,
        web: bool,
        system: str = SYSTEM,
        max_tokens: int = MAX_TOKENS,
        images: tuple[bytes, ...] = (),
    ) -> str:
        """``images`` are JPEG screenshots for vision-capable models."""
        key = self._key() or ""
        if not key:
            raise OtherAIError("no key", user_message=f"{self.label} isn't connected.")
        try:
            return await self._ask(key, question, model, web, system, max_tokens, images)
        except OtherAIError as exc:
            if web and str(exc).startswith("http 400"):  # search not offered here: plain answer
                log.info("%s: web search unavailable; asking without it", self.label)
                return await self._ask(key, question, model, False, system, max_tokens, images)
            raise

    async def _ask(
        self, key: str, question: str, model: str, web: bool, system: str, max_tokens: int,
        images: tuple[bytes, ...] = (),
    ) -> str:  # fmt: skip
        pics = [base64.b64encode(i).decode() for i in images]
        if self.provider == "claude":
            content: Any = question
            if pics:
                content = [
                    *({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                   "data": p}} for p in pics),
                    {"type": "text", "text": question},
                ]  # fmt: skip
            body: dict[str, Any] = {
                "model": model, "max_tokens": max_tokens, "system": system,
                "messages": [{"role": "user", "content": content}],
            }  # fmt: skip
            if web:
                body["tools"] = [CLAUDE_WEB_SEARCH]
            data = await self._request("POST", f"{ANTHROPIC}/messages", key, json=body)
            blocks = data.get("content") or []
            parts = [b.get("text", "") for b in blocks if b.get("type") == "text"]
        elif self.provider == "gemini":
            body = {
                "systemInstruction": {"parts": [{"text": system}]},
                "contents": [
                    {
                        "role": "user",
                        "parts": [
                            *(
                                {"inline_data": {"mime_type": "image/jpeg", "data": p}}
                                for p in pics
                            ),
                            {"text": question},
                        ],
                    }
                ],
                "generationConfig": {"maxOutputTokens": max_tokens},
            }
            if web:
                body["tools"] = [{"google_search": {}}]
            url = f"{GEMINI}/models/{model}:generateContent"
            data = await self._request("POST", url, key, json=body)
            candidates = data.get("candidates") or [{}]
            parts = [
                p.get("text", "") for p in (candidates[0].get("content") or {}).get("parts") or []
            ]
        else:
            user_input: Any = question
            if pics:
                user_input = [{"role": "user", "content": [
                    {"type": "input_text", "text": question},
                    *({"type": "input_image", "image_url": f"data:image/jpeg;base64,{p}"}
                      for p in pics),
                ]}]  # fmt: skip
            body = {"model": model, "instructions": system, "input": user_input,
                    "max_output_tokens": max_tokens}  # fmt: skip
            if web:
                body["tools"] = [{"type": "web_search"}]
            data = await self._request("POST", f"{OPENAI}/responses", key, json=body)
            parts = [
                c.get("text", "")
                for item in data.get("output") or []
                if item.get("type") == "message"
                for c in item.get("content") or []
                if c.get("type") == "output_text"
            ]
        answer = "".join(parts).strip()
        if not answer:
            raise OtherAIError("empty", user_message=f"{self.label} didn't return an answer.")
        return answer
