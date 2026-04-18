"""Velocity calc: rolling 24h delta vs 7d baseline daily-rate.

Score = velocity_24h / max(baseline_24h, 0.5)   (0.5 floor avoids div-by-zero pump)

Threshold (from settings.velocity_threshold) decides "alertable" vs noise.
"""
from __future__ import annotations

import time
from collections.abc import Sequence

from gitsignal.schemas.models import HotRepo


DAY_S = 86400


def compute_velocity(snapshots: Sequence[tuple[int, int]]) -> tuple[int, float, float]:
    """Given ordered [(ts, stars), ...] return (velocity_24h, baseline_24h, score).

    velocity_24h: stars now − stars closest to (now − 24h)
    baseline_24h: (stars now − stars closest to (now − 7d)) / 7
    score: velocity_24h / max(baseline_24h, 0.5)
    """
    if not snapshots:
        return 0, 0.0, 0.0
    snaps = sorted(snapshots, key=lambda x: x[0])
    now_ts, now_stars = snaps[-1]
    h24_ago = _closest_before(snaps, now_ts - DAY_S)
    d7_ago = _closest_before(snaps, now_ts - 7 * DAY_S)
    velocity_24h = max(0, now_stars - h24_ago[1]) if h24_ago else 0
    baseline_24h = (now_stars - d7_ago[1]) / 7.0 if d7_ago else 0.0
    score = velocity_24h / max(baseline_24h, 0.5)
    return velocity_24h, baseline_24h, score


def _closest_before(snaps: Sequence[tuple[int, int]], target_ts: int) -> tuple[int, int] | None:
    """Snapshot at-or-before target_ts (latest one ≤ target)."""
    out = None
    for ts, stars in snaps:
        if ts <= target_ts:
            out = (ts, stars)
        else:
            break
    return out


def rank_hot(repos_with_meta: list[dict], limit: int = 20) -> list[HotRepo]:
    """Build ranked HotRepo list from list of {meta..., snapshots: [(ts, stars), ...]}."""
    out: list[HotRepo] = []
    for r in repos_with_meta:
        snaps = r.get("snapshots", [])
        v24, b24, score = compute_velocity(snaps)
        latest_stars = snaps[-1][1] if snaps else r.get("stars", 0)
        out.append(HotRepo(
            repo_full_name=r["repo_full_name"],
            url=r.get("url"),
            description=r.get("description"),
            language=r.get("language"),
            stars=latest_stars,
            forks=r.get("forks", 0),
            velocity_24h=v24,
            baseline_24h=round(b24, 2),
            velocity_score=round(score, 2),
            snapshots=snaps,
        ))
    out.sort(key=lambda x: x.velocity_score, reverse=True)
    return out[:limit]
