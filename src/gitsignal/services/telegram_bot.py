"""Tiny Telegram bot client — only sendMessage. No long polling."""
from __future__ import annotations

import time

import httpx
from loguru import logger

from gitsignal.core.config import settings
from gitsignal.core.database import connection
from gitsignal.schemas.models import HotRepo


class TelegramBot:
    BASE = "https://api.telegram.org"
    TIMEOUT_S = 10.0

    def __init__(self, token: str | None = None) -> None:
        self._token = token if token is not None else settings.telegram_bot_token

    @property
    def enabled(self) -> bool:
        return bool(self._token)

    async def send(self, chat_id: int, text: str) -> bool:
        if not self.enabled:
            return False
        url = f"{self.BASE}/bot{self._token}/sendMessage"
        try:
            async with httpx.AsyncClient(timeout=self.TIMEOUT_S) as client:
                resp = await client.post(
                    url,
                    json={
                        "chat_id": chat_id,
                        "text": text,
                        "parse_mode": "HTML",
                        "disable_web_page_preview": True,
                    },
                )
                if resp.status_code == 200:
                    return True
                logger.warning("Telegram send {} → HTTP {}: {}", chat_id, resp.status_code, resp.text[:200])
                return False
        except Exception as exc:
            logger.warning("Telegram send {} failed: {}", chat_id, exc)
            return False

    async def dispatch_alerts(self, topic: str, alertable: list[HotRepo]) -> int:
        """For each subscriber to `topic`, send all alertable repos.
        De-dups via `alerts` table — each (repo, day) sent only once per chat.
        """
        if not self.enabled or not alertable:
            return 0
        db = await connection()
        try:
            cur = await db.execute(
                "SELECT telegram_chat_id, topics_csv FROM subscribers WHERE enabled = 1"
            )
            rows = await cur.fetchall()
            subs = [(int(r["telegram_chat_id"]), r["topics_csv"].split(",")) for r in rows]
        finally:
            await db.close()

        relevant = [(cid, topics) for cid, topics in subs if topic in topics]
        if not relevant:
            return 0

        sent = 0
        for chat_id, _ in relevant:
            for r in alertable:
                if await self._already_sent(chat_id, r.repo_full_name):
                    continue
                msg = self._format(topic, r)
                if await self.send(chat_id, msg):
                    await self._record_sent(chat_id, r.repo_full_name, r.velocity_score)
                    sent += 1
        return sent

    @staticmethod
    def _format(topic: str, r: HotRepo) -> str:
        return (
            f"🚀 <b>{r.repo_full_name}</b> взлетает в #{topic}\n"
            f"⭐ {r.stars:,} (+{r.velocity_24h} за 24ч, baseline {r.baseline_24h:.1f}/день)\n"
            f"📈 velocity ×{r.velocity_score:.1f}\n"
            f'<i>{(r.description or "")[:200]}</i>\n'
            f"{r.url or ''}"
        )

    @staticmethod
    async def _already_sent(chat_id: int, repo: str, window_h: int = 24) -> bool:
        cutoff = int(time.time()) - window_h * 3600
        db = await connection()
        try:
            cur = await db.execute(
                """SELECT 1 FROM alerts
                   WHERE repo_full_name = ? AND sent_at > ?
                     AND id IN (SELECT id FROM alerts WHERE repo_full_name = ?
                                ORDER BY sent_at DESC LIMIT 50)""",
                (repo, cutoff, repo),
            )
            return (await cur.fetchone()) is not None
        finally:
            await db.close()

    @staticmethod
    async def _record_sent(chat_id: int, repo: str, score: float) -> None:
        db = await connection()
        try:
            await db.execute(
                """INSERT OR IGNORE INTO alerts
                   (repo_full_name, topic, velocity_score, sent_at) VALUES (?, ?, ?, ?)""",
                (repo, "", score, int(time.time())),
            )
            await db.commit()
        finally:
            await db.close()
