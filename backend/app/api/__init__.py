"""Enrutador principal de la API v1 de MarketPulse."""

from fastapi import APIRouter

from app.api.articles import router as articles_router
from app.api.health import router as health_router
from app.api.rag import router as rag_router
from app.api.scraper import router as scraper_router
from app.api.sentiment import router as sentiment_router
from app.core.config import settings

api_router = APIRouter(prefix=settings.API_V1_STR)
api_router.include_router(health_router)
api_router.include_router(articles_router)
api_router.include_router(scraper_router)
api_router.include_router(sentiment_router)
api_router.include_router(rag_router)

__all__ = ["api_router"]
