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
from gitsignal.services.velocity import compute_velocity, compute_weighted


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


def check_weighted_velocity() -> int:
    now = int(time.time())
    stars_snaps = [
        (now - 7 * 86400, 100),
        (now - 1 * 86400, 140),
        (now, 200),  # v24=60
    ]
    forks_snaps = [
        (now - 7 * 86400, 10),
        (now - 1 * 86400, 14),
        (now, 30),  # v24=16
    ]
    m = compute_weighted(stars_snaps, forks_snaps)
    # stars: baseline = (200-100)/7 ~= 14.28, score = 60 / 14.28 ~= 4.2
    # forks: baseline = (30-10)/7 ~= 2.857, score = 16 / 2.857 ~= 5.6
    # weighted = 0.5 * 4.2 + 0.5 * 5.6 ~= 4.9
    if m["velocity_24h"] != 60:
        logger.error("weighted v24h_stars expected 60, got {}", m["velocity_24h"]); return 1
    if m["velocity_24h_forks"] != 16:
        logger.error("weighted v24h_forks expected 16, got {}", m["velocity_24h_forks"]); return 1
    expected_weighted = 0.5 * m["stars_score"] + 0.5 * m["forks_score"]
    if abs(m["velocity_score"] - expected_weighted) > 0.01:
        logger.error("weighted mismatch: {} vs {}", m["velocity_score"], expected_weighted); return 1
    if not (3.0 < m["velocity_score"] < 7.0):
        logger.error("weighted score sanity fail: {}", m["velocity_score"]); return 1
    logger.info(
        "weighted OK: stars_score={:.2f} forks_score={:.2f} weighted={:.2f}",
        m["stars_score"], m["forks_score"], m["velocity_score"],
    )
    return 0


async def check_delete_topic() -> int:
    db = await connection()
    try:
        await db.execute(
            "INSERT OR REPLACE INTO topics(topic, last_crawl_ts, enabled, created_at) "
            "VALUES (?, 0, 1, ?)",
            ("smoke-delete-xyz", int(time.time())),
        )
        await db.execute(
            "INSERT OR REPLACE INTO repo_snapshots(repo_full_name, ts, stars, forks, watchers, open_issues, topic) "
            "VALUES (?, ?, 10, 1, 0, 0, ?)",
            ("smoke/fake", int(time.time()), "smoke-delete-xyz"),
        )
        await db.commit()
    finally:
        await db.close()

    # simulate DELETE endpoint logic
    from gitsignal.api.topics import delete_topic
    res = await delete_topic("smoke-delete-xyz", purge=True)
    if not res.get("disabled"):
        logger.error("delete_topic did not disable: {}", res); return 1
    if res.get("snapshots_purged", 0) < 1:
        logger.error("delete_topic purge=true did not remove snapshots: {}", res); return 1

    db = await connection()
    try:
        cur = await db.execute("SELECT enabled FROM topics WHERE topic = ?", ("smoke-delete-xyz",))
        row = await cur.fetchone()
        if not row or row["enabled"] != 0:
            logger.error("topic not soft-deleted"); return 1
        cur = await db.execute(
            "SELECT COUNT(*) AS c FROM repo_snapshots WHERE topic = ?", ("smoke-delete-xyz",)
        )
        row = await cur.fetchone()
        if row["c"] != 0:
            logger.error("snapshots not purged, count={}", row["c"]); return 1
    finally:
        await db.close()
    logger.info("delete_topic OK (soft + purge)")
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
    fails += check_weighted_velocity()
    fails += await check_github()
    fails += await check_crawler()
    fails += await check_feed()
    fails += await check_delete_topic()
    if fails:
        logger.error("smoke FAILED ({})", fails); return 1
    logger.info("smoke PASSED")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
