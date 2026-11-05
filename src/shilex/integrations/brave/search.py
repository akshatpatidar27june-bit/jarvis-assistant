"""Brave Search API client (https://api-dashboard.search.brave.com).

The user's own API key lives in the OS keychain. Only the search text is sent
to Brave; results come back as titles, links and short descriptions.
"""

from __future__ import annotations

import html
import logging
import re
from dataclasses import dataclass
from typing import Any

import httpx

from shilex.core.errors import ShilexError
from shilex.credentials.store import CredentialKey, CredentialStore

log = logging.getLogger(__name__)

SEARCH_URL = "https://api.search.brave.com/res/v1/web/search"
_TAGS = re.compile(r"<[^>]+>")


class SearchError(ShilexError):
    pass


@dataclass(frozen=True)
class SearchResult:
    title: str
    url: str
    snippet: str
    age: str = ""


def _clean(text: str) -> str:
    return html.unescape(_TAGS.sub("", text or "")).strip()


class BraveSearch:
    def __init__(self, credentials: CredentialStore, http: httpx.AsyncClient | None = None) -> None:
        self._credentials = credentials
        self._http = http or httpx.AsyncClient(timeout=12)

    def has_key(self) -> bool:
        return self._credentials.exists(CredentialKey.BRAVE_API_KEY)

    async def search(
        self, query: str, count: int = 6, key: str | None = None
    ) -> list[SearchResult]:
        key = key or self._credentials.get(CredentialKey.BRAVE_API_KEY)
        if not key:
            raise SearchError("no key", user_message="Add a Brave Search key in Connections.")
        try:
            resp = await self._http.get(
                SEARCH_URL,
                params={"q": query, "count": count, "safesearch": "moderate"},
                headers={"X-Subscription-Token": key, "Accept": "application/json"},
            )
        except httpx.HTTPError as exc:
            raise SearchError(
                type(exc).__name__, user_message="Couldn't reach Brave Search."
            ) from exc
        if resp.status_code in (401, 403, 422):
            raise SearchError(
                str(resp.status_code), user_message="Brave Search didn't accept the key."
            )
        if resp.status_code == 429:
            raise SearchError("429", user_message="Brave Search limit reached for now.")
        if resp.status_code >= 400:
            log.warning("brave search -> %s", resp.status_code)
            raise SearchError(str(resp.status_code), user_message="Brave Search returned an error.")
        return [r for r in (_result(i) for i in _items(resp.json())) if r][:count]


def _items(data: dict[str, Any]) -> list[dict[str, Any]]:
    return list((data.get("web") or {}).get("results") or [])


def _result(item: dict[str, Any]) -> SearchResult | None:
    url = str(item.get("url") or "")
    if not url:
        return None
    return SearchResult(
        title=_clean(str(item.get("title") or "")),
        url=url,
        snippet=_clean(str(item.get("description") or "")),
        age=str(item.get("age") or ""),
    )
