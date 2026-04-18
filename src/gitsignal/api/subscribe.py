"""POST /subscribe — register Telegram chat_id with topics. Idempotent (upsert)."""
from __future__ import annotations

import time

from fastapi import APIRouter, HTTPException

from gitsignal.core.config import settings
from gitsignal.core.database import connection
from gitsignal.schemas.models import SubscribeRequest, SubscribeResponse
from gitsignal.services.crawler import Crawler

router = APIRouter(prefix="/subscribe", tags=["subscribe"])


@router.post("", response_model=SubscribeResponse)
async def subscribe(req: SubscribeRequest) -> SubscribeResponse:
    if not settings.telegram_bot_token:
        raise HTTPException(503, "Telegram alerts disabled — admin has not configured bot token")
    topics = [t.strip().lower() for t in req.topics if t.strip()]
    if not topics:
        raise HTTPException(400, "At least one topic required")

    # Make sure each topic is registered for crawling
    crawler = Crawler()
    for t in topics:
        await crawler.add_topic(t)

    db = await connection()
    try:
        await db.execute(
            """INSERT INTO subscribers (telegram_chat_id, topics_csv, created_at, enabled)
               VALUES (?, ?, ?, 1)
               ON CONFLICT(telegram_chat_id) DO UPDATE SET
                   topics_csv = excluded.topics_csv,
                   enabled = 1""",
            (req.telegram_chat_id, ",".join(topics), int(time.time())),
        )
        await db.commit()
    finally:
        await db.close()

    return SubscribeResponse(telegram_chat_id=req.telegram_chat_id, topics=topics, enabled=True)


@router.delete("/{chat_id}", status_code=204)
async def unsubscribe(chat_id: int) -> None:
    db = await connection()
    try:
        await db.execute("UPDATE subscribers SET enabled = 0 WHERE telegram_chat_id = ?", (chat_id,))
        await db.commit()
    finally:
        await db.close()
