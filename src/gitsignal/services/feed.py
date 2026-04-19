"""Feed builder: pulls snapshots per topic, ranks by weighted velocity."""
from __future__ import annotations

from collections import defaultdict

from gitsignal.core.database import connection
from gitsignal.schemas.models import HotRepo
from gitsignal.services.velocity import rank_hot


async def build_feed(topic: str, limit: int = 20) -> list[HotRepo]:
    topic = topic.strip().lower()
    db = await connection()
    try:
        cur = await db.execute(
            """SELECT repo_full_name, ts, stars, forks, description, language, url
               FROM repo_snapshots
               WHERE topic = ?
               ORDER BY repo_full_name, ts ASC""",
            (topic,),
        )
        rows = await cur.fetchall()
    finally:
        await db.close()

    by_repo: dict[str, dict] = {}
    star_snaps: dict[str, list[tuple[int, int]]] = defaultdict(list)
    fork_snaps: dict[str, list[tuple[int, int]]] = defaultdict(list)
    for row in rows:
        name = row["repo_full_name"]
        star_snaps[name].append((row["ts"], row["stars"]))
        fork_snaps[name].append((row["ts"], row["forks"]))
        by_repo[name] = {
            "repo_full_name": name,
            "url": row["url"],
            "description": row["description"],
            "language": row["language"],
            "forks": row["forks"],
        }
    repos_with_meta = []
    for name, meta in by_repo.items():
        meta["snapshots"] = star_snaps[name]
        meta["forks_snapshots"] = fork_snaps[name]
        repos_with_meta.append(meta)
    return rank_hot(repos_with_meta, limit=limit)
