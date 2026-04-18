"""Smoke: import graph, DB schema, GitHub search, velocity calc."""
from __future__ import annotations

import asyncio
import sys
import time

from loguru import logger

from gitsignal.core.database import init_db, connection
from gitsignal.services.crawler import Crawler
from gitsignal.services.feed import build_feed
from gitsignal.services.github import GitHubClient
from gitsignal.services.velocity import compute_velocity


async def check_db() -> int:
    await init_db()
    db = await connection()
    try:
        cur = await db.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = {r["name"] for r in await cur.fetchall()}
    finally:
        await db.close()
    expected = {"topics", "repo_snapshots", "subscribers", "alerts"}
    missing = expected - tables
    if missing:
        logger.error("DB missing tables: {}", missing)
        return 1
    logger.info("DB OK, tables: {}", tables)
    return 0


async def check_github() -> int:
    items = await GitHubClient().search_by_topic("langchain", per_page=5)
    if not items:
        logger.warning("GitHub search returned 0 — likely rate-limited or no token")
        return 0  # not fatal
    logger.info("GitHub search OK: {} items", len(items))
    return 0


def check_velocity() -> int:
    now = int(time.time())
    snaps = [
        (now - 7 * 86400, 100),
        (now - 6 * 86400, 105),
        (now - 5 * 86400, 110),
        (now - 4 * 86400, 116),
        (now - 3 * 86400, 122),
        (now - 2 * 86400, 130),
        (now - 1 * 86400, 140),
        (now, 200),
    ]
    v24, b24, score = compute_velocity(snaps)
    if v24 != 60:
        logger.error("velocity_24h expected 60, got {}", v24); return 1
    expected_baseline = (200 - 100) / 7
    if abs(b24 - expected_baseline) > 0.01:
        logger.error("baseline_24h expected {}, got {}", expected_baseline, b24); return 1
    logger.info("velocity OK: v24={} b24={:.2f} score={:.2f}", v24, b24, score)
    return 0


async def check_crawler() -> int:
    crawler = Crawler()
    await crawler.add_topic("test-smoke-topic-xyz")
    n = await crawler.trigger_initial_crawl("test-smoke-topic-xyz")
    logger.info("Crawler test snapshot count: {}", n)
    return 0


async def check_feed() -> int:
    repos = await build_feed("test-smoke-topic-xyz", limit=5)
    logger.info("Feed builder OK, {} ranked repos", len(repos))
    return 0


async def main() -> int:
    fails = 0
    fails += await check_db()
    fails += check_velocity()
    fails += await check_github()
    fails += await check_crawler()
    fails += await check_feed()
    if fails:
        logger.error("smoke FAILED ({})", fails); return 1
    logger.info("smoke PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
