"""Topic CRUD: add a topic + trigger initial crawl."""
from __future__ import annotations

import time

from fastapi import APIRouter, HTTPException

from gitsignal.core.database import connection
from gitsignal.schemas.models import TopicAdd
from gitsignal.services.crawler import Crawler

router = APIRouter(prefix="/topics", tags=["topics"])


@router.get("")
async def list_topics() -> list[dict]:
    db = await connection()
    try:
        cur = await db.execute(
            "SELECT topic, last_crawl_ts, enabled, created_at FROM topics ORDER BY created_at DESC"
        )
        return [dict(r) for r in await cur.fetchall()]
    finally:
        await db.close()


@router.post("", status_code=201)
async def add_topic(req: TopicAdd) -> dict:
    topic = req.topic.strip().lower()
    if not topic.replace("-", "").replace("_", "").replace(".", "").isalnum():
        raise HTTPException(400, "Topic must be alphanumeric (with - _ . allowed)")
    crawler = Crawler()
    await crawler.add_topic(topic)
    snapped = await crawler.trigger_initial_crawl(topic)
    return {"topic": topic, "initial_repos_snapshotted": snapped}
