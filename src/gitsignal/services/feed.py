"""Feed builder: pulls snapshots per topic, ranks by velocity."""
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
    snaps_by_repo: dict[str, list[tuple[int, int]]] = defaultdict(list)
    for row in rows:
        name = row["repo_full_name"]
        snaps_by_repo[name].append((row["ts"], row["stars"]))
        # latest meta wins — last loop iteration overwrites
        by_repo[name] = {
            "repo_full_name": name,
            "url": row["url"],
            "description": row["description"],
            "language": row["language"],
            "forks": row["forks"],
        }
    repos_with_meta = []
    for name, meta in by_repo.items():
        meta["snapshots"] = snaps_by_repo[name]
        repos_with_meta.append(meta)
    return rank_hot(repos_with_meta, limit=limit)
