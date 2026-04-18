"""aiosqlite init + schema migration. WAL mode for concurrent reads."""
from __future__ import annotations

import os
from pathlib import Path

import aiosqlite
from loguru import logger

from gitsignal.core.config import settings


SCHEMA = """
CREATE TABLE IF NOT EXISTS topics (
    topic         TEXT PRIMARY KEY,
    last_crawl_ts INTEGER NOT NULL DEFAULT 0,
    enabled       INTEGER NOT NULL DEFAULT 1,
    created_at    INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS repo_snapshots (
    repo_full_name TEXT NOT NULL,
    ts             INTEGER NOT NULL,
    stars          INTEGER NOT NULL,
    forks          INTEGER NOT NULL,
    watchers       INTEGER NOT NULL,
    open_issues    INTEGER NOT NULL,
    description    TEXT,
    language       TEXT,
    url            TEXT,
    topic          TEXT NOT NULL,
    PRIMARY KEY (repo_full_name, ts)
);
CREATE INDEX IF NOT EXISTS idx_snapshots_topic_ts ON repo_snapshots(topic, ts DESC);
CREATE INDEX IF NOT EXISTS idx_snapshots_repo_ts  ON repo_snapshots(repo_full_name, ts DESC);

CREATE TABLE IF NOT EXISTS subscribers (
    telegram_chat_id INTEGER PRIMARY KEY,
    topics_csv       TEXT NOT NULL,
    created_at       INTEGER NOT NULL,
    enabled          INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS alerts (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    repo_full_name TEXT NOT NULL,
    topic          TEXT NOT NULL,
    velocity_score REAL NOT NULL,
    sent_at        INTEGER NOT NULL,
    UNIQUE (repo_full_name, sent_at)
);
CREATE INDEX IF NOT EXISTS idx_alerts_repo ON alerts(repo_full_name, sent_at DESC);
"""


def _resolve_db_path() -> str:
    p = settings.db_path
    parent = Path(p).parent
    if not parent.exists():
        # Fallback to local path if /data is not writable (dev mode)
        try:
            parent.mkdir(parents=True, exist_ok=True)
        except (PermissionError, OSError):
            local = Path.cwd() / "gitsignal.db"
            logger.warning("DB path {} not writable, falling back to {}", p, local)
            return str(local)
    return p


_DB_PATH = _resolve_db_path()


async def init_db() -> None:
    async with aiosqlite.connect(_DB_PATH) as db:
        await db.execute("PRAGMA journal_mode=WAL")
        await db.execute("PRAGMA synchronous=NORMAL")
        await db.executescript(SCHEMA)
        await db.commit()
    logger.info("DB ready at {}", _DB_PATH)


def get_db_path() -> str:
    return _DB_PATH


async def connection() -> aiosqlite.Connection:
    """Open a fresh connection — caller is responsible for closing."""
    db = await aiosqlite.connect(_DB_PATH)
    db.row_factory = aiosqlite.Row
    return db
