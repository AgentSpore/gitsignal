from fastapi import APIRouter

from gitsignal import __version__
from gitsignal.core.config import settings

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> dict:
    return {
        "status": "ok",
        "service": "gitsignal",
        "version": __version__,
        "github_token_configured": bool(settings.github_token),
        "telegram_bot_configured": bool(settings.telegram_bot_token),
    }
