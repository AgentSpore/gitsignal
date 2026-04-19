"""Topic CRUD: add a topic + trigger initial crawl."""
from __future__ import annotations

import time

from fastapi import APIRouter, HTTPException, Query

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


@router.delete("/{topic}")
async def delete_topic(
    topic: str,
    purge: bool = Query(False, description="Also remove all repo_snapshots for this topic"),
) -> dict:
    """Soft-delete (enabled=0). With purge=true, also wipe historical snapshots."""
    topic = topic.strip().lower()
    db = await connection()
    try:
        cur = await db.execute("SELECT topic FROM topics WHERE topic = ?", (topic,))
        if not await cur.fetchone():
            raise HTTPException(404, f"Topic '{topic}' not found")
        await db.execute("UPDATE topics SET enabled = 0 WHERE topic = ?", (topic,))
        purged = 0
        if purge:
            cur = await db.execute(
                "DELETE FROM repo_snapshots WHERE topic = ?", (topic,)
            )
            purged = cur.rowcount or 0
        await db.commit()
    finally:
        await db.close()
    return {"topic": topic, "disabled": True, "snapshots_purged": purged}
