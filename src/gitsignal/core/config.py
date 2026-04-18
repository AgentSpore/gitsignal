"""Settings via pydantic-settings."""
from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # GitHub: optional but strongly recommended (60 req/h anon vs 5000 req/h authed)
    github_token: str = ""
    # Telegram bot: optional, only needed for alert dispatch
    telegram_bot_token: str = ""

    # DB path — /data for docker volume, fallback to local file
    db_path: str = "/data/gitsignal.db"

    # Crawler tuning
    crawl_interval_min: int = 60          # tick per topic per hour
    repos_per_topic: int = 50             # top-N repos crawled per topic
    snapshot_retention_days: int = 14     # keep history for velocity baseline

    # Velocity threshold: alert when 24h_rate > X * 7d_baseline_rate
    velocity_threshold: float = 2.0       # 2x baseline = "взлетает"
    min_stars_for_alert: int = 50         # ignore tiny repos under this

    # Concurrency
    crawl_concurrency: int = 4

    port: int = 8896


settings = Settings()
