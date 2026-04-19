"""Weighted velocity calc: combines stars + forks signal vs 7d baseline.

Weighted score (v0.1.1):
    stars_score  = v24h_stars / max(b7d_stars_daily, 0.5)
    forks_score  = v24h_forks / max(b7d_forks_daily, 0.3)
    weighted     = 0.5 * stars_score + 0.5 * forks_score

Forks matter: they mean "people actually use it", not just bookmark.
Threshold (settings.velocity_threshold) applies to the weighted score.
"""
from __future__ import annotations

from collections.abc import Sequence

from gitsignal.schemas.models import HotRepo


DAY_S = 86400


def compute_velocity_stars(snapshots: Sequence[tuple[int, int]]) -> tuple[int, float, float]:
    """[(ts, stars), ...] -> (v24h, baseline_daily_7d, score).

    score = v24h / max(baseline, 0.5)
    """
    return _compute(snapshots, floor=0.5)


def compute_velocity_forks(snapshots: Sequence[tuple[int, int]]) -> tuple[int, float, float]:
    """[(ts, forks), ...] -> (v24h, baseline_daily_7d, score).

    score = v24h / max(baseline, 0.3)  -- forks move slower, lower floor.
    """
    return _compute(snapshots, floor=0.3)


def _compute(snapshots: Sequence[tuple[int, int]], floor: float) -> tuple[int, float, float]:
    if not snapshots:
        return 0, 0.0, 0.0
    snaps = sorted(snapshots, key=lambda x: x[0])
    now_ts, now_val = snaps[-1]
    h24 = _closest_before(snaps, now_ts - DAY_S)
    d7 = _closest_before(snaps, now_ts - 7 * DAY_S)
    v24 = max(0, now_val - h24[1]) if h24 else 0
    baseline = (now_val - d7[1]) / 7.0 if d7 else 0.0
    score = v24 / max(baseline, floor)
    return v24, baseline, score


def compute_weighted(
    stars_snaps: Sequence[tuple[int, int]],
    forks_snaps: Sequence[tuple[int, int]],
) -> dict:
    """Return all velocity metrics keyed for HotRepo fields."""
    s_v24, s_base, s_score = compute_velocity_stars(stars_snaps)
    f_v24, f_base, f_score = compute_velocity_forks(forks_snaps)
    weighted = 0.5 * s_score + 0.5 * f_score
    return {
        "velocity_24h": s_v24,
        "baseline_24h": s_base,
        "stars_score": s_score,
        "velocity_24h_forks": f_v24,
        "baseline_forks_24h": f_base,
        "forks_score": f_score,
        "velocity_score": weighted,
    }


# Legacy 3-tuple API kept for backward compat with older smoke/tests.
def compute_velocity(snapshots: Sequence[tuple[int, int]]) -> tuple[int, float, float]:
    return compute_velocity_stars(snapshots)


def _closest_before(snaps: Sequence[tuple[int, int]], target_ts: int) -> tuple[int, int] | None:
    out = None
    for ts, val in snaps:
        if ts <= target_ts:
            out = (ts, val)
        else:
            break
    return out


def rank_hot(repos_with_meta: list[dict], limit: int = 20) -> list[HotRepo]:
    """Build ranked HotRepo list.

    Each input dict: {repo_full_name, url, description, language, forks, stars?,
                      snapshots: [(ts, stars), ...],
                      forks_snapshots: [(ts, forks), ...]}.
    """
    out: list[HotRepo] = []
    for r in repos_with_meta:
        snaps = r.get("snapshots", [])
        fsnaps = r.get("forks_snapshots", [])
        m = compute_weighted(snaps, fsnaps)
        latest_stars = snaps[-1][1] if snaps else r.get("stars", 0)
        latest_forks = fsnaps[-1][1] if fsnaps else r.get("forks", 0)
        out.append(HotRepo(
            repo_full_name=r["repo_full_name"],
            url=r.get("url"),
            description=r.get("description"),
            language=r.get("language"),
            stars=latest_stars,
            forks=latest_forks,
            velocity_24h=m["velocity_24h"],
            baseline_24h=round(m["baseline_24h"], 2),
            stars_score=round(m["stars_score"], 2),
            velocity_24h_forks=m["velocity_24h_forks"],
            baseline_forks_24h=round(m["baseline_forks_24h"], 2),
            forks_score=round(m["forks_score"], 2),
            velocity_score=round(m["velocity_score"], 2),
            snapshots=snaps,
        ))
    out.sort(key=lambda x: x.velocity_score, reverse=True)
    return out[:limit]
