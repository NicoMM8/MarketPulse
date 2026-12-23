"""
Endpoint REST para consultas RAG financieras (/api/v1/rag/query).
"""

from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.sentiment import get_rag_service
from app.core.database import get_db
from app.schemas.sentiment import RAGQueryResponse
from app.services.nlp.llm_client import LLMConnectionError, LLMResponseError
from app.services.nlp.rag_service import FinancialRAGService

router = APIRouter(prefix="/rag", tags=["rag"])


class RAGQueryRequest(BaseModel):
    """Cuerpo de entrada para una consulta RAG sobre noticias almacenadas."""
    query: str = Field(..., min_length=3, max_length=500, description="Pregunta financiera a responder.")
    ticker: Optional[str] = Field(default=None, description="Ticker bursátil opcional (ej. SAN.MC).")
    source: Optional[str] = Field(default=None, description="Portal opcional (yahoo_finance, investing).")
    date_from: Optional[datetime] = Field(default=None, description="Fecha mínima de contexto.")
    date_to: Optional[datetime] = Field(default=None, description="Fecha máxima de contexto.")
    max_articles: int = Field(default=5, ge=1, le=15, description="Máximo de noticias de contexto.")


@router.post("/query", response_model=RAGQueryResponse, summary="Consulta RAG de mercado")
async def query_rag(
    payload: RAGQueryRequest,
    session: AsyncSession = Depends(get_db),
    rag_service: FinancialRAGService = Depends(get_rag_service),
) -> RAGQueryResponse:
    """Recupera noticias relevantes de SQLite y sintetiza sentimiento agregado con LM Studio."""
    try:
        return await rag_service.query_market_sentiment(
            session=session,
            query=payload.query,
            ticker=payload.ticker,
            source=payload.source,
            date_from=payload.date_from,
            date_to=payload.date_to,
            max_articles=payload.max_articles,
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
