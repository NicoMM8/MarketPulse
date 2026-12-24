"""
Endpoint REST para ejecutar el pipeline de scraping bajo demanda (/api/v1/scraper/run).
"""

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.services.scraper.pipeline import NewsIngestionPipeline

router = APIRouter(prefix="/scraper", tags=["scraper"])


class ScraperRunRequest(BaseModel):
    """Parámetros opcionales para lanzar la extracción de noticias."""
    source: Optional[str] = Field(
        default=None,
        description="Portal concreto a ejecutar ('yahoo_finance' o 'investing'). Si es nulo, ejecuta todos.",
    )
    limit: int = Field(
        default=10,
        ge=1,
        le=50,
        description="Máximo de noticias a extraer por fuente.",
    )


class ScraperRunResponse(BaseModel):
    """Resumen de métricas tras ejecutar el pipeline de ingestión."""
    total_scraped: int
    new_inserted: int
    duplicates_skipped: int
    duration_seconds: float
    by_source: dict[str, int]
    tickers_detected: list[str]


def get_ingestion_pipeline() -> NewsIngestionPipeline:
    """Dependencia inyectable para permitir mocks del pipeline en tests."""
    return NewsIngestionPipeline()


@router.post("/run", response_model=ScraperRunResponse, summary="Ejecutar scraping de noticias")
async def run_scraper_endpoint(
    payload: ScraperRunRequest = ScraperRunRequest(),
    session: AsyncSession = Depends(get_db),
    pipeline: NewsIngestionPipeline = Depends(get_ingestion_pipeline),
) -> ScraperRunResponse:
    """Lanza la extracción de noticias financieras y persiste las nuevas en SQLite."""
    try:
        if payload.source:
            stats = await pipeline.run_single(
                session=session,
                source_name=payload.source,
                limit=payload.limit,
            )
        else:
            stats = await pipeline.run(session=session, limit_per_source=payload.limit)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    return ScraperRunResponse(
        total_scraped=stats.total_scraped,
        new_inserted=stats.new_inserted,
        duplicates_skipped=stats.duplicates_skipped,
        duration_seconds=stats.duration_seconds,
        by_source=stats.by_source,
        tickers_detected=sorted(stats.tickers_detected),
    )
