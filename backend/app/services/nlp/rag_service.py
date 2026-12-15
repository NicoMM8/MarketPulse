"""
Servicio RAG (Retrieval-Augmented Generation) para análisis financiero (Issue #17).
Orquesta la recuperación de noticias desde SQLite mediante ArticleRepository,
el ensamblado de contexto acotado y la inferencia estructurada contra LM Studio.
"""

from datetime import datetime
import logging
from typing import Optional

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.article import Article
from app.models.repository import ArticleRepository
from app.schemas.sentiment import (
    ArticleSentimentAnalysis,
    RAGQueryResponse,
    SentimentLabel,
    SentimentResult,
)
from app.services.nlp.llm_client import LLMConnectionError, LLMResponseError, LMStudioClient
from app.services.nlp.prompts import (
    SENTIMENT_JSON_SCHEMA,
    build_article_messages,
    build_rag_messages,
    parse_sentiment_response,
)

logger = logging.getLogger("marketpulse.rag")


class FinancialRAGService:
    """Coordina la recuperación documental en SQLite y el análisis de sentimiento con LLM local."""

    def __init__(
        self,
        llm_client: Optional[LMStudioClient] = None,
        use_json_schema: bool = True,
    ):
        self.llm_client = llm_client or LMStudioClient()
        self.use_json_schema = use_json_schema

    def _response_format(self) -> Optional[dict]:
        """Devuelve el esquema JSON estricto si está habilitado."""
        return SENTIMENT_JSON_SCHEMA if self.use_json_schema else None

    def _parse_or_raise(self, raw_response: str) -> SentimentResult:
        """Convierte la respuesta del modelo a SentimentResult o eleva LLMResponseError."""
        try:
            return parse_sentiment_response(raw_response)
        except ValueError as exc:
            logger.warning("Salida del modelo no válida para el esquema esperado: %s", exc)
            raise LLMResponseError(str(exc)) from exc

    async def analyze_article(
        self,
        article: Article,
        include_examples: bool = True,
    ) -> ArticleSentimentAnalysis:
        """Analiza el sentimiento bursátil de un artículo individual guardado en base de datos."""
        messages = build_article_messages(
            title=article.title,
            content=article.content,
            tickers=article.tickers,
            include_examples=include_examples,
        )

        raw = await self.llm_client.chat_completion(
            messages=messages,
            response_format=self._response_format(),
        )
        sentiment = self._parse_or_raise(raw)

        return ArticleSentimentAnalysis(
            article_id=article.id,
            article_title=article.title,
            article_url=article.url,
            sentiment=sentiment,
            model_name=self.llm_client.model_name,
        )

    async def analyze_latest(
        self,
        session: AsyncSession,
        limit: int = 5,
        source: Optional[str] = None,
    ) -> list[ArticleSentimentAnalysis]:
        """
        Recupera los últimos artículos almacenados y evalúa su sentimiento uno a uno.
        Se ejecuta de forma secuencial para no saturar la cola de inferencia de LM Studio en local.
        """
        repo = ArticleRepository(session)
        articles = await repo.list_articles(limit=limit, source=source)

        results: list[ArticleSentimentAnalysis] = []
        for article in articles:
            try:
                analysis = await self.analyze_article(article)
                results.append(analysis)
            except LLMConnectionError:
                # Si el servidor local está caído o inaccesible, cortamos de inmediato
                raise
            except LLMResponseError as exc:
                logger.warning(
                    "Se omitió el artículo id=%s por error de formato en la respuesta: %s",
                    article.id,
                    exc,
                )

        return results

    async def query_market_sentiment(
        self,
        session: AsyncSession,
        query: str,
        ticker: Optional[str] = None,
        source: Optional[str] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
        max_articles: int = 5,
    ) -> RAGQueryResponse:
        """
        Ejecuta el flujo completo RAG:
        1. Retrieval: busca en SQLite las noticias más relevantes para la consulta o ticker.
        2. Augmented: construye el contexto acotado con las noticias recuperadas.
        3. Generation: solicita al LLM local el sentimiento agregado y su justificación.
        """
        clean_ticker = ticker.strip().upper() if ticker and ticker.strip() else None
        repo = ArticleRepository(session)

        articles = await repo.search_for_rag(
            ticker=clean_ticker,
            query=query,
            source=source,
            date_from=date_from,
            date_to=date_to,
            limit=max_articles,
        )

        # Fallback razonable: si buscaron un ticker concreto pero la frase de consulta no coincidió
        # literalmente con el texto, recuperamos las noticias recientes de ese ticker.
        if not articles and clean_ticker:
            articles = await repo.get_recent_by_ticker(ticker=clean_ticker, limit=max_articles)

        # Sin evidencia en base de datos no llamamos al LLM para evitar alucinaciones
        if not articles:
            empty_sentiment = SentimentResult(
                label=SentimentLabel.NEUTRAL,
                score=0.0,
                confidence=0.0,
                reasoning=(
                    "No se encontraron noticias recientes en la base de datos local "
                    "para respaldar un análisis con evidencia documental."
                ),
                affected_tickers=[clean_ticker] if clean_ticker else [],
            )
            return RAGQueryResponse(
                query=query,
                ticker=clean_ticker,
                articles_used=0,
                summary=empty_sentiment.reasoning,
                aggregate_sentiment=empty_sentiment,
                model_name=self.llm_client.model_name,
            )

        messages = build_rag_messages(
            query=query,
            articles=articles,
            ticker=clean_ticker,
        )

        raw = await self.llm_client.chat_completion(
            messages=messages,
            response_format=self._response_format(),
        )
        sentiment = self._parse_or_raise(raw)

        return RAGQueryResponse(
            query=query,
            ticker=clean_ticker,
            articles_used=len(articles),
            summary=sentiment.reasoning,
            aggregate_sentiment=sentiment,
            model_name=self.llm_client.model_name,
        )
