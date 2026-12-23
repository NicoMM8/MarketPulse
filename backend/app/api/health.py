"""
Endpoint de salud del sistema (/api/v1/health).
Comprueba conectividad con SQLite y disponibilidad opcional de LM Studio.
"""

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.models.repository import ArticleRepository
from app.models.sentiment_repository import SentimentRepository
from app.services.nlp.llm_client import LMStudioClient

router = APIRouter(tags=["health"])


class HealthResponse(BaseModel):
    """Estado operativo de los componentes del backend."""
    status: str
    version: str
    database: str
    lm_studio: str
    articles_count: int
    analyses_count: int


def get_llm_client() -> LMStudioClient:
    """Dependencia inyectable para facilitar mocks en tests."""
    return LMStudioClient()


@router.get("/health", response_model=HealthResponse, summary="Estado del sistema")
async def health_check(
    session: AsyncSession = Depends(get_db),
    llm_client: LMStudioClient = Depends(get_llm_client),
) -> HealthResponse:
    """Verifica el estado de la base de datos local y del servidor LM Studio."""
    articles_count = await ArticleRepository(session).count_articles()
    analyses_count = await SentimentRepository(session).count_analyses()
    lm_online = await llm_client.check_health()

    return HealthResponse(
        status="ok",
        version=settings.VERSION,
        database="ok",
        lm_studio="online" if lm_online else "offline",
        articles_count=articles_count,
        analyses_count=analyses_count,
    )
