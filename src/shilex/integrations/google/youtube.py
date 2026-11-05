"""Find songs and videos with the official YouTube Data API (read-only).

Used to play a specific song: search here, then open its YouTube Music link,
which starts playing by itself. Needs the youtube.readonly scope on the
user's Google sign-in and the YouTube Data API enabled in their Cloud project.
"""

from __future__ import annotations

import html
import logging
from dataclasses import dataclass
from typing import Any

import httpx

from shilex.core.errors import ShilexError
from shilex.integrations.google.auth import SCOPE_YOUTUBE, GoogleAuthError, GoogleSession

log = logging.getLogger(__name__)

SEARCH_URL = "https://www.googleapis.com/youtube/v3/search"
MUSIC_CATEGORY = "10"


class YouTubeError(ShilexError):
    pass


@dataclass(frozen=True)
class Video:
    id: str
    title: str
    channel: str

    @property
    def music_url(self) -> str:
        return f"https://music.youtube.com/watch?v={self.id}"


class YouTubeSearch:
    def __init__(self, auth: GoogleSession, http: httpx.AsyncClient | None = None) -> None:
        self._auth = auth
        self._http = http or httpx.AsyncClient(timeout=15)

    def signed_in(self) -> bool:
        return self._auth.is_connected()

    def problem(self) -> str:
        if not self._auth.is_connected():
            return "Google isn't connected (Connections → Google account)."
        if SCOPE_YOUTUBE not in self._auth.granted_scopes():
            return "YouTube access isn't granted yet: Connections → Google account → Reconnect."
        return ""

    async def songs(self, query: str, limit: int = 5) -> list[Video]:
        """Music videos first; falls back to any video if the music category is empty."""
        found = await self._search(query, limit, MUSIC_CATEGORY)
        return found or await self._search(query, limit, None)

    async def _search(self, query: str, limit: int, category: str | None) -> list[Video]:
        params: dict[str, Any] = {
            "part": "snippet",
            "type": "video",
            "q": query,
            "maxResults": limit,
            "safeSearch": "none",
        }
        if category:
            params["videoCategoryId"] = category
        token = await self._auth.access_token()
        try:
            resp = await self._http.get(
                SEARCH_URL, params=params, headers={"Authorization": f"Bearer {token}"}
            )
        except httpx.HTTPError as exc:
            raise YouTubeError(type(exc).__name__, user_message="Couldn't reach YouTube.") from exc
        if resp.status_code == 401:
            raise GoogleAuthError("401", user_message="Google access expired. Reconnect Google.")
        if resp.status_code == 403:
            reason = _reason(resp)
            log.warning("youtube search: 403 %s", reason)
            if reason in ("accessNotConfigured", "SERVICE_DISABLED"):
                raise YouTubeError(
                    reason,
                    user_message="The YouTube Data API v3 is turned off in your Google Cloud "
                    "project. Enable it there (same project as Gmail), then try again.",
                )
            if reason == "quotaExceeded":
                raise YouTubeError(reason, user_message="YouTube's daily search limit is used up.")
            raise YouTubeError(reason, user_message="YouTube access missing. Reconnect Google.")
        if resp.status_code >= 400:
            raise YouTubeError(str(resp.status_code), user_message="YouTube returned an error.")
        return [v for v in (_video(i) for i in resp.json().get("items") or []) if v]


def _video(item: dict[str, Any]) -> Video | None:
    vid = (item.get("id") or {}).get("videoId")
    snippet = item.get("snippet") or {}
    if not vid:
        return None
    return Video(
        id=str(vid),
        title=html.unescape(str(snippet.get("title") or "")),
        channel=html.unescape(str(snippet.get("channelTitle") or "")),
    )


def _reason(resp: httpx.Response) -> str:
    try:
        errors = resp.json()["error"].get("errors") or [{}]
        details = resp.json()["error"].get("details") or [{}]
        return str(errors[0].get("reason") or details[0].get("reason") or "")
    except Exception:
        return ""
