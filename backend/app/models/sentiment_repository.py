"""
Repositorio para la entidad ArticleSentiment.
Gestiona la persistencia de análisis de sentimiento, caché por artículo/modelo
y consultas de métricas agregadas y evolución temporal.
"""

from collections import defaultdict
from datetime import datetime
from typing import Optional

from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.article import Article
from app.models.sentiment import ArticleSentiment
from app.schemas.sentiment import ArticleSentimentAnalysis, SentimentLabel


class SentimentRepository:
    """Gestor de persistencia y métricas sobre análisis de sentimiento."""

    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_by_article(
        self,
        article_id: int,
        model_name: Optional[str] = None,
    ) -> Optional[ArticleSentiment]:
        """Obtiene el análisis guardado para un artículo (opcionalmente filtrado por modelo)."""
        stmt = (
            select(ArticleSentiment)
            .where(ArticleSentiment.article_id == article_id)
            .order_by(ArticleSentiment.analyzed_at.desc())
        )
        if model_name:
            stmt = stmt.where(ArticleSentiment.model_name == model_name)

        result = await self.session.execute(stmt.limit(1))
        return result.scalar_one_or_none()

    async def save_analysis(self, analysis: ArticleSentimentAnalysis) -> ArticleSentiment:
        """
        Guarda o actualiza el análisis de sentimiento de un artículo para un modelo concreto.
        Requiere que `analysis.article_id` no sea nulo.
        """
        if analysis.article_id is None:
            raise ValueError("No se puede persistir un análisis sin article_id.")

        label_value = (
            analysis.sentiment.label.value
            if isinstance(analysis.sentiment.label, SentimentLabel)
            else str(analysis.sentiment.label)
        )

        existing = await self.get_by_article(
            article_id=analysis.article_id,
            model_name=analysis.model_name,
        )

        if existing:
            existing.label = label_value
            existing.score = analysis.sentiment.score
            existing.confidence = analysis.sentiment.confidence
            existing.reasoning = analysis.sentiment.reasoning
            existing.affected_tickers = list(analysis.sentiment.affected_tickers)
            existing.analyzed_at = analysis.analyzed_at
            await self.session.commit()
            await self.session.refresh(existing)
            return existing

        record = ArticleSentiment(
            article_id=analysis.article_id,
            label=label_value,
            score=analysis.sentiment.score,
            confidence=analysis.sentiment.confidence,
            reasoning=analysis.sentiment.reasoning,
            affected_tickers=list(analysis.sentiment.affected_tickers),
            model_name=analysis.model_name,
            analyzed_at=analysis.analyzed_at,
        )
        self.session.add(record)
        await self.session.commit()
        await self.session.refresh(record)
        return record

    @staticmethod
    def _filtered_query(
        ticker: Optional[str] = None,
        label: Optional[str] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
    ):
        """Construye consulta base uniendo Article para filtrar por ticker, etiqueta o fechas."""
        stmt = (
            select(ArticleSentiment)
            .join(Article, ArticleSentiment.article_id == Article.id)
            .options(selectinload(ArticleSentiment.article))
            .order_by(Article.published_at.desc(), ArticleSentiment.analyzed_at.desc())
        )

        if label:
            stmt = stmt.where(ArticleSentiment.label == label.strip().lower())
        if date_from:
            stmt = stmt.where(Article.published_at >= date_from)
        if date_to:
            stmt = stmt.where(Article.published_at <= date_to)

        clean_ticker = ticker.strip().upper() if ticker and ticker.strip() else None
        if clean_ticker:
            stmt = stmt.where(
                or_(
                    cast(ArticleSentiment.affected_tickers, String).ilike(f'%"{clean_ticker}"%'),
                    cast(Article.tickers, String).ilike(f'%"{clean_ticker}"%'),
                )
            )

        return stmt, clean_ticker

    @staticmethod
    def _matches_ticker(record: ArticleSentiment, clean_ticker: Optional[str]) -> bool:
        """Verifica coincidencia exacta de ticker sobre las listas JSON."""
        if not clean_ticker:
            return True
        aff = [t.upper() for t in (record.affected_tickers or [])]
        art_tickers = [t.upper() for t in (record.article.tickers or [])] if record.article else []
        return clean_ticker in aff or clean_ticker in art_tickers

    async def list_analyses(
        self,
        skip: int = 0,
        limit: int = 50,
        ticker: Optional[str] = None,
        label: Optional[str] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
    ) -> list[ArticleSentiment]:
        """Lista análisis persistidos con filtros opcionales y paginación."""
        stmt, clean_ticker = self._filtered_query(
            ticker=ticker,
            label=label,
            date_from=date_from,
            date_to=date_to,
        )
        if not clean_ticker:
            stmt = stmt.offset(skip).limit(limit)

        result = await self.session.execute(stmt)
        records = list(result.scalars().all())

        if clean_ticker:
            records = [r for r in records if self._matches_ticker(r, clean_ticker)]
            return records[skip : skip + limit]

        return records

    async def get_summary_metrics(
        self,
        ticker: Optional[str] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
    ) -> dict:
        """Calcula métricas agregadas (total, media de score/confianza y distribución)."""
        records = await self.list_analyses(
            skip=0,
            limit=10_000,
            ticker=ticker,
            date_from=date_from,
            date_to=date_to,
        )

        distribution = {"positivo": 0, "negativo": 0, "neutral": 0}
        if not records:
            return {
                "total_analyzed": 0,
                "avg_score": 0.0,
                "avg_confidence": 0.0,
                "distribution": distribution,
            }

        for r in records:
            if r.label in distribution:
                distribution[r.label] += 1

        total = len(records)
        avg_score = round(sum(r.score for r in records) / total, 4)
        avg_confidence = round(sum(r.confidence for r in records) / total, 4)

        return {
            "total_analyzed": total,
            "avg_score": avg_score,
            "avg_confidence": avg_confidence,
            "distribution": distribution,
        }

    async def get_timeline_metrics(
        self,
        ticker: Optional[str] = None,
        date_from: Optional[datetime] = None,
        date_to: Optional[datetime] = None,
    ) -> list[dict]:
        """Agrupa el sentimiento medio por fecha de publicación (YYYY-MM-DD)."""
        records = await self.list_analyses(
            skip=0,
            limit=10_000,
            ticker=ticker,
            date_from=date_from,
            date_to=date_to,
        )

        buckets: dict[str, list[ArticleSentiment]] = defaultdict(list)
        for record in records:
            ref_dt = record.article.published_at if record.article else record.analyzed_at
            day_key = ref_dt.date().isoformat()
            buckets[day_key].append(record)

        timeline = []
        for day_key in sorted(buckets.keys()):
            day_records = buckets[day_key]
            count = len(day_records)
            timeline.append({
                "date": day_key,
                "count": count,
                "avg_score": round(sum(r.score for r in day_records) / count, 4),
                "positivo": sum(1 for r in day_records if r.label == SentimentLabel.POSITIVO.value),
                "negativo": sum(1 for r in day_records if r.label == SentimentLabel.NEGATIVO.value),
                "neutral": sum(1 for r in day_records if r.label == SentimentLabel.NEUTRAL.value),
            })

        return timeline

    async def count_analyses(self) -> int:
        """Devuelve el número total de análisis almacenados."""
        stmt = select(func.count(ArticleSentiment.id))
        result = await self.session.execute(stmt)
        return result.scalar_one() or 0
