"""Watchlist ack endpoint — actual persistence is client-side (localStorage)."""
from __future__ import annotations

import re

from fastapi import APIRouter, HTTPException

router = APIRouter(prefix="/watchlist", tags=["watchlist"])

_SLUG_RE = re.compile(r"^[A-Za-z0-9_.\-]+$")


@router.post("/{owner}/{name}")
async def pin_repo(owner: str, name: str) -> dict:
    """Stateless ack. Frontend pins locally (stateless public API)."""
    if not _SLUG_RE.match(owner) or not _SLUG_RE.match(name):
        raise HTTPException(400, "Invalid owner/name")
    return {"repo_full_name": f"{owner}/{name}", "pinned": True, "storage": "client"}
