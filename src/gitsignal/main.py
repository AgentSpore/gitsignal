"""FastAPI app factory + APScheduler hook for crawler/alerts.

Schedule:
  - Crawl tick every CRAWL_INTERVAL_MIN minutes (per-topic gather)
  - Alert dispatch every CRAWL_INTERVAL_MIN+1 minutes (right after crawl)
"""
from __future__ import annotations

from contextlib import asynccontextmanager

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.interval import IntervalTrigger
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from loguru import logger

from gitsignal import __version__
from gitsignal.api import alerts as alerts_api
from gitsignal.api import feed, health, repos, subscribe, topics, watchlist
from gitsignal.core.config import settings
from gitsignal.core.database import init_db
from gitsignal.services.alerts import dispatch_alerts_for_all_topics
from gitsignal.services.crawler import Crawler
from gitsignal.services.telegram_bot import TelegramBot


_scheduler: AsyncIOScheduler | None = None


async def _crawl_job() -> None:
    try:
        await Crawler().crawl_all()
    except Exception as exc:
        logger.error("Crawl job failed: {}", exc)


async def _alerts_job() -> None:
    try:
        await dispatch_alerts_for_all_topics(TelegramBot())
    except Exception as exc:
        logger.error("Alerts job failed: {}", exc)


@asynccontextmanager
async def lifespan(app: FastAPI):  # noqa: ARG001
    await init_db()
    global _scheduler
    _scheduler = AsyncIOScheduler()
    _scheduler.add_job(
        _crawl_job,
        IntervalTrigger(minutes=settings.crawl_interval_min),
        id="crawl_all",
        max_instances=1,
        coalesce=True,
    )
    _scheduler.add_job(
        _alerts_job,
        IntervalTrigger(minutes=settings.crawl_interval_min + 1),
        id="dispatch_alerts",
        max_instances=1,
        coalesce=True,
    )
    _scheduler.start()
    logger.info("GitSignal {} ready (crawl every {}m)", __version__, settings.crawl_interval_min)
    try:
        yield
    finally:
        if _scheduler:
            _scheduler.shutdown(wait=False)


def create_app() -> FastAPI:
    app = FastAPI(
        title="GitSignal",
        description="Early-warning radar for GitHub repos by velocity",
        version=__version__,
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(health.router, prefix="/api")
    app.include_router(topics.router, prefix="/api")
    app.include_router(feed.router, prefix="/api")
    app.include_router(subscribe.router, prefix="/api")
    app.include_router(repos.router, prefix="/api")
    app.include_router(alerts_api.router, prefix="/api")
    app.include_router(watchlist.router, prefix="/api")
    app.mount("/", StaticFiles(directory="src/gitsignal/static", html=True), name="static")
    return app


app = create_app()
