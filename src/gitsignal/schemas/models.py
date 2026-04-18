"""Pydantic DTOs for API + service boundaries."""
from __future__ import annotations

from pydantic import BaseModel, Field


class TopicAdd(BaseModel):
    topic: str = Field(min_length=1, max_length=100, description="GitHub topic, e.g. 'langchain'")


class RepoSnapshot(BaseModel):
    repo_full_name: str
    ts: int
    stars: int
    forks: int
    watchers: int
    open_issues: int
    description: str | None = None
    language: str | None = None
    url: str | None = None
    topic: str


class HotRepo(BaseModel):
    """One entry in the velocity feed."""

    repo_full_name: str
    url: str | None
    description: str | None
    language: str | None
    stars: int
    forks: int
    velocity_24h: int = Field(description="Star delta in last 24h")
    baseline_24h: float = Field(description="Average daily star delta over last 7d")
    velocity_score: float = Field(description="ratio = velocity_24h / max(baseline_24h, 0.5)")
    snapshots: list[tuple[int, int]] = Field(
        default_factory=list,
        description="[(unix_ts, stars), ...] for sparkline rendering",
    )


class FeedResponse(BaseModel):
    topic: str
    generated_at: int
    repos: list[HotRepo]


class SubscribeRequest(BaseModel):
    telegram_chat_id: int = Field(description="User's Telegram chat ID — get via @userinfobot")
    topics: list[str] = Field(min_length=1, max_length=10)


class SubscribeResponse(BaseModel):
    telegram_chat_id: int
    topics: list[str]
    enabled: bool
