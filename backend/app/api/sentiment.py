"""
Endpoints REST para análisis de sentimiento, caché y métricas agregadas (/api/v1/sentiment).
"""

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.repository import ArticleRepository
from app.models.sentiment_repository import SentimentRepository
from app.schemas.sentiment import ArticleSentimentAnalysis, SentimentResult
from app.services.nlp.llm_client import LLMConnectionError, LLMResponseError
from app.services.nlp.rag_service import FinancialRAGService

router = APIRouter(prefix="/sentiment", tags=["sentiment"])


class SentimentDistribution(BaseModel):
    """Conteo de noticias por categoría de sentimiento."""
    positivo: int
    negativo: int
    neutral: int


class SentimentMetricsResponse(BaseModel):
    """Métricas agregadas de sentimiento financiero."""
    total_analyzed: int
    avg_score: float
    avg_confidence: float
    distribution: SentimentDistribution


class SentimentTimelinePoint(BaseModel):
    """Punto diario para gráficos de evolución temporal del sentimiento."""
    date: str
    count: int
    avg_score: float
    positivo: int
    negativo: int
    neutral: int


def get_rag_service() -> FinancialRAGService:
    """Dependencia inyectable del servicio RAG/NLP."""
    return FinancialRAGService()


@router.get(
    "/analyses",
    response_model=list[ArticleSentimentAnalysis],
    summary="Listar análisis persistidos",
)
async def list_analyses(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=20, ge=1, le=100),
    ticker: Optional[str] = Query(default=None),
    label: Optional[str] = Query(default=None),
    date_from: Optional[datetime] = Query(default=None),
    date_to: Optional[datetime] = Query(default=None),
    session: AsyncSession = Depends(get_db),
) -> list[ArticleSentimentAnalysis]:
    """Devuelve análisis de sentimiento almacenados en SQLite."""
    records = await SentimentRepository(session).list_analyses(
        skip=skip,
        limit=limit,
        ticker=ticker,
        label=label,
        date_from=date_from,
        date_to=date_to,
    )
    return [
        ArticleSentimentAnalysis(
            article_id=rec.article_id,
            article_title=rec.article.title if rec.article else f"Artículo #{rec.article_id}",
            article_url=rec.article.url if rec.article else None,
            sentiment=SentimentResult(
                label=rec.label,
                score=rec.score,
                confidence=rec.confidence,
                reasoning=rec.reasoning,
                affected_tickers=rec.affected_tickers,
            ),
            model_name=rec.model_name,
            analyzed_at=rec.analyzed_at,
        )
        for rec in records
    ]


@router.get(
    "/metrics",
    response_model=SentimentMetricsResponse,
    summary="Métricas agregadas de sentimiento",
)
async def get_sentiment_metrics(
    ticker: Optional[str] = Query(default=None),
    date_from: Optional[datetime] = Query(default=None),
    date_to: Optional[datetime] = Query(default=None),
    session: AsyncSession = Depends(get_db),
) -> SentimentMetricsResponse:
    """Calcula medias y distribución de sentimiento sobre análisis persistidos."""
    metrics = await SentimentRepository(session).get_summary_metrics(
        ticker=ticker,
        date_from=date_from,
        date_to=date_to,
    )
    return SentimentMetricsResponse(**metrics)


@router.get(
    "/timeline",
    response_model=list[SentimentTimelinePoint],
    summary="Evolución temporal del sentimiento",
)
async def get_sentiment_timeline(
    ticker: Optional[str] = Query(default=None),
    date_from: Optional[datetime] = Query(default=None),
    date_to: Optional[datetime] = Query(default=None),
    session: AsyncSession = Depends(get_db),
) -> list[SentimentTimelinePoint]:
    """Devuelve la serie diaria de sentimiento medio y conteos por etiqueta."""
    timeline = await SentimentRepository(session).get_timeline_metrics(
        ticker=ticker,
        date_from=date_from,
        date_to=date_to,
    )
    return [SentimentTimelinePoint(**point) for point in timeline]


@router.post(
    "/analyze/{article_id}",
    response_model=ArticleSentimentAnalysis,
    summary="Analizar un artículo por ID",
)
async def analyze_article_by_id(
    article_id: int,
    force: bool = Query(default=False, description="Si es true, recalcula ignorando la caché."),
    session: AsyncSession = Depends(get_db),
    rag_service: FinancialRAGService = Depends(get_rag_service),
) -> ArticleSentimentAnalysis:
    """Analiza una noticia concreta (reutilizando caché si existe) y persiste el resultado."""
    article = await ArticleRepository(session).get_by_id(article_id)
    if article is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Artículo con id={article_id} no encontrado.",
        )

    try:
        return await rag_service.analyze_article(
            article=article,
            session=session,
            use_cache=not force,
            persist=True,
        )
    except LLMConnectionError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Servidor LM Studio no disponible: {exc}",
        ) from exc
    except LLMResponseError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Respuesta inválida del modelo de lenguaje: {exc}",
        ) from exc


@router.post(
    "/analyze-latest",
    response_model=list[ArticleSentimentAnalysis],
    summary="Analizar últimas noticias",
)
async def analyze_latest_articles(
    limit: int = Query(default=5, ge=1, le=20),
    source: Optional[str] = Query(default=None),
    force: bool = Query(default=False),
    session: AsyncSession = Depends(get_db),
    rag_service: FinancialRAGService = Depends(get_rag_service),
) -> list[ArticleSentimentAnalysis]:
    """Ejecuta el análisis de sentimiento sobre las noticias más recientes."""
    try:
        return await rag_service.analyze_latest(
            session=session,
            limit=limit,
            source=source,
            use_cache=not force,
            persist=True,
        )
    except LLMConnectionError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Servidor LM Studio no disponible: {exc}",
        ) from exc
