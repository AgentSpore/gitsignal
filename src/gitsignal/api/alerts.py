"""POST /alerts/preview — dry-run: which repos would fire for Telegram, without sending."""
from __future__ import annotations

import time

from fastapi import APIRouter
from pydantic import BaseModel, Field

from gitsignal.core.config import settings
from gitsignal.schemas.models import HotRepo
from gitsignal.services.feed import build_feed

router = APIRouter(prefix="/alerts", tags=["alerts"])


class AlertPreviewRequest(BaseModel):
    topic: str = Field(min_length=1, max_length=100)


class AlertPreviewResponse(BaseModel):
    topic: str
    generated_at: int
    threshold_velocity: float
    threshold_min_stars: int
    candidates_total: int
    alertable: list[HotRepo]


@router.post("/preview", response_model=AlertPreviewResponse)
async def alerts_preview(req: AlertPreviewRequest) -> AlertPreviewResponse:
    topic = req.topic.strip().lower()
    feed = await build_feed(topic, limit=50)
    alertable = [
        r for r in feed
        if r.velocity_score >= settings.velocity_threshold
        and r.stars >= settings.min_stars_for_alert
        and r.velocity_24h > 0
    ]
    return AlertPreviewResponse(
        topic=topic,
        generated_at=int(time.time()),
        threshold_velocity=settings.velocity_threshold,
        threshold_min_stars=settings.min_stars_for_alert,
        candidates_total=len(feed),
        alertable=alertable,
    )
