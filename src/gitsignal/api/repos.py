"""GET /repos/{owner}/{name}/history — all snapshots for sparkline/detail."""
from __future__ import annotations

import re

from fastapi import APIRouter, HTTPException

from gitsignal.core.database import connection

router = APIRouter(prefix="/repos", tags=["repos"])

_SLUG_RE = re.compile(r"^[A-Za-z0-9_.\-]+$")


@router.get("/{owner}/{name}/history")
async def repo_history(owner: str, name: str) -> dict:
    if not _SLUG_RE.match(owner) or not _SLUG_RE.match(name):
        raise HTTPException(400, "Invalid owner/name")
    full = f"{owner}/{name}"
    db = await connection()
    try:
        cur = await db.execute(
            """SELECT ts, stars, forks, watchers, open_issues, description, language, url, topic
               FROM repo_snapshots
               WHERE repo_full_name = ?
               ORDER BY ts ASC""",
            (full,),
        )
        rows = [dict(r) for r in await cur.fetchall()]
    finally:
        await db.close()
    if not rows:
        raise HTTPException(404, f"No history for {full}")
    latest = rows[-1]
    return {
        "repo_full_name": full,
        "description": latest["description"],
        "language": latest["language"],
        "url": latest["url"],
        "topic": latest["topic"],
        "snapshots": [
            {"ts": r["ts"], "stars": r["stars"], "forks": r["forks"]}
            for r in rows
        ],
    }
