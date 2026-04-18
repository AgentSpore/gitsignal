"""Alert dispatcher: per-tick, run velocity calc per topic and push to Telegram."""
from __future__ import annotations

from loguru import logger

from gitsignal.core.config import settings
from gitsignal.core.database import connection
from gitsignal.services.feed import build_feed
from gitsignal.services.telegram_bot import TelegramBot


async def dispatch_alerts_for_all_topics(bot: TelegramBot) -> int:
    if not bot.enabled:
        return 0
    db = await connection()
    try:
        cur = await db.execute("SELECT topic FROM topics WHERE enabled = 1")
        topics = [r["topic"] for r in await cur.fetchall()]
    finally:
        await db.close()

    total = 0
    for topic in topics:
        feed = await build_feed(topic, limit=10)
        alertable = [
            r for r in feed
            if r.velocity_score >= settings.velocity_threshold
            and r.stars >= settings.min_stars_for_alert
            and r.velocity_24h > 0
        ]
        if not alertable:
            continue
        n = await bot.dispatch_alerts(topic, alertable)
        if n:
            logger.info("Alerts: topic={} sent={} repos", topic, n)
            total += n
    return total
