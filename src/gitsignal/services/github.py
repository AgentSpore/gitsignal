"""Thin GitHub REST client. Search by topic with sort=updated.

Auth: optional `Authorization: Bearer <token>` — bumps quota 60 → 5000 req/h.
Without token: still works, just slower / harder to crawl many topics.
"""
from __future__ import annotations

import asyncio
import time
from typing import Any

import httpx
from loguru import logger

from gitsignal.core.config import settings


class GitHubClient:
    BASE = "https://api.github.com"
    UA = {"User-Agent": "GitSignal/0.1", "Accept": "application/vnd.github+json"}
    TIMEOUT_S = 20.0

    def __init__(self, token: str | None = None) -> None:
        self._token = token if token is not None else settings.github_token

    def _headers(self) -> dict[str, str]:
        h = dict(self.UA)
        if self._token:
            h["Authorization"] = f"Bearer {self._token}"
        return h

    async def search_by_topic(self, topic: str, per_page: int = 50) -> list[dict[str, Any]]:
        """Search repos by topic, ordered by recent push (proxy for activity)."""
        per_page = min(per_page, 100)
        params = {
            "q": f"topic:{topic.strip().lower()} sort:updated",
            "per_page": per_page,
        }
        try:
            async with httpx.AsyncClient(timeout=self.TIMEOUT_S, headers=self._headers()) as client:
                resp = await client.get(f"{self.BASE}/search/repositories", params=params)
                if resp.status_code == 403:
                    reset = resp.headers.get("X-RateLimit-Reset", "?")
                    logger.warning("GitHub 403 (rate-limited?), reset={}", reset)
                    return []
                if resp.status_code != 200:
                    logger.warning("GitHub search {} → HTTP {}", topic, resp.status_code)
                    return []
                return resp.json().get("items", []) or []
        except Exception as exc:
            logger.warning("GitHub search {} failed: {}", topic, exc)
            return []

    async def rate_limit(self) -> dict[str, Any] | None:
        try:
            async with httpx.AsyncClient(timeout=self.TIMEOUT_S, headers=self._headers()) as client:
                resp = await client.get(f"{self.BASE}/rate_limit")
                if resp.status_code == 200:
                    return resp.json()
        except Exception as exc:
            logger.warning("rate_limit fetch failed: {}", exc)
        return None
