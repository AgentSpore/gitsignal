"""Per-topic crawler. Periodically fetches GitHub repos for each registered topic
and stores time-series snapshots. Drives velocity calc + alerting downstream.
"""
from __future__ import annotations

import asyncio
import time
from collections.abc import Iterable

from loguru import logger

from gitsignal.core.config import settings
from gitsignal.core.database import connection
from gitsignal.services.github import GitHubClient


class Crawler:
    def __init__(self, gh: GitHubClient | None = None) -> None:
        self.gh = gh or GitHubClient()
        self._sem = asyncio.Semaphore(settings.crawl_concurrency)

    async def list_active_topics(self) -> list[str]:
        db = await connection()
        try:
            cur = await db.execute("SELECT topic FROM topics WHERE enabled = 1")
            rows = await cur.fetchall()
            return [r["topic"] for r in rows]
        finally:
            await db.close()

    async def crawl_all(self) -> int:
        topics = await self.list_active_topics()
        if not topics:
            logger.info("Crawler: no active topics, skipping tick")
            return 0
        results = await asyncio.gather(*(self._crawl_topic(t) for t in topics), return_exceptions=True)
        total = 0
        for t, r in zip(topics, results, strict=True):
            if isinstance(r, Exception):
                logger.warning("crawl topic={} failed: {}", t, r)
            else:
                total += int(r or 0)
        logger.info("Crawler tick: {} repos snapshotted across {} topics", total, len(topics))
        return total

    async def _crawl_topic(self, topic: str) -> int:
        async with self._sem:
            items = await self.gh.search_by_topic(topic, per_page=settings.repos_per_topic)
            if not items:
                return 0
            now = int(time.time())
            await self._upsert_snapshots(items, topic, now)
            await self._mark_topic_crawled(topic, now)
            return len(items)

    async def _upsert_snapshots(self, items: Iterable[dict], topic: str, now_ts: int) -> None:
        db = await connection()
        try:
            for it in items:
                await db.execute(
                    """INSERT OR REPLACE INTO repo_snapshots
                       (repo_full_name, ts, stars, forks, watchers, open_issues,
                        description, language, url, topic)
                       VALUES (?,?,?,?,?,?,?,?,?,?)""",
                    (
                        it["full_name"],
                        now_ts,
                        int(it.get("stargazers_count") or 0),
                        int(it.get("forks_count") or 0),
                        int(it.get("watchers_count") or 0),
                        int(it.get("open_issues_count") or 0),
                        (it.get("description") or "")[:500],
                        it.get("language"),
                        it.get("html_url"),
                        topic,
                    ),
                )
            # Retention: drop snapshots older than N days
            cutoff = now_ts - settings.snapshot_retention_days * 86400
            await db.execute("DELETE FROM repo_snapshots WHERE ts < ?", (cutoff,))
            await db.commit()
        finally:
            await db.close()

    async def _mark_topic_crawled(self, topic: str, ts: int) -> None:
        db = await connection()
        try:
            await db.execute("UPDATE topics SET last_crawl_ts = ? WHERE topic = ?", (ts, topic))
            await db.commit()
        finally:
            await db.close()

    async def add_topic(self, topic: str) -> None:
        topic = topic.strip().lower()
        now = int(time.time())
        db = await connection()
        try:
            await db.execute(
                """INSERT OR IGNORE INTO topics (topic, last_crawl_ts, enabled, created_at)
                   VALUES (?, 0, 1, ?)""",
                (topic, now),
            )
            await db.commit()
        finally:
            await db.close()

    async def trigger_initial_crawl(self, topic: str) -> int:
        """Run one immediate crawl for a freshly added topic so user sees data right away."""
        return await self._crawl_topic(topic.strip().lower())
