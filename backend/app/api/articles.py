"""
Endpoints REST para consulta de noticias financieras (/api/v1/articles).
"""

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.repository import ArticleRepository
from app.schemas.article import ArticleResponse

router = APIRouter(prefix="/articles", tags=["articles"])


class ArticleListResponse(BaseModel):
    """Respuesta paginada de noticias financieras."""
    items: list[ArticleResponse]
    total: int
    skip: int
    limit: int


@router.get("", response_model=ArticleListResponse, summary="Listar noticias")
async def list_articles(
    skip: int = Query(default=0, ge=0, description="Desplazamiento para paginación."),
    limit: int = Query(default=20, ge=1, le=100, description="Máximo de noticias por página."),
    source: Optional[str] = Query(default=None, description="Filtrar por portal (yahoo_finance, investing)."),
    ticker: Optional[str] = Query(default=None, description="Filtrar por símbolo bursátil (ej. SAN.MC)."),
    date_from: Optional[datetime] = Query(default=None, description="Fecha mínima de publicación (ISO 8601)."),
    date_to: Optional[datetime] = Query(default=None, description="Fecha máxima de publicación (ISO 8601)."),
    session: AsyncSession = Depends(get_db),
) -> ArticleListResponse:
    """Devuelve noticias almacenadas ordenadas por fecha de publicación descendente."""
    repo = ArticleRepository(session)
    items = await repo.list_articles(
        skip=skip,
        limit=limit,
        source=source,
        ticker=ticker,
        date_from=date_from,
        date_to=date_to,
    )
    total = await repo.count_articles()
    return ArticleListResponse(
        items=[ArticleResponse.model_validate(item) for item in items],
        total=total,
        skip=skip,
        limit=limit,
    )


@router.get("/tickers", response_model=list[str], summary="Listar tickers disponibles")
async def list_available_tickers(
    session: AsyncSession = Depends(get_db),
) -> list[str]:
    """Devuelve los símbolos bursátiles únicos indexados en la base de datos."""
    return await ArticleRepository(session).list_tickers()


@router.get("/{article_id}", response_model=ArticleResponse, summary="Detalle de noticia")
async def get_article(
    article_id: int,
    session: AsyncSession = Depends(get_db),
) -> ArticleResponse:
    """Obtiene una noticia financiera por su identificador."""
    article = await ArticleRepository(session).get_by_id(article_id)
    if article is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Artículo con id={article_id} no encontrado.",
        )
    return ArticleResponse.model_validate(article)
