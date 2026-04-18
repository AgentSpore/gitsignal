"""GET /feed/{topic} — top hot repos by velocity score."""
from __future__ import annotations

import time

from fastapi import APIRouter, Query

from gitsignal.schemas.models import FeedResponse
from gitsignal.services.feed import build_feed

router = APIRouter(prefix="/feed", tags=["feed"])


@router.get("/{topic}", response_model=FeedResponse)
async def feed(topic: str, limit: int = Query(20, ge=1, le=50)) -> FeedResponse:
    repos = await build_feed(topic, limit=limit)
    return FeedResponse(topic=topic.strip().lower(), generated_at=int(time.time()), repos=repos)
