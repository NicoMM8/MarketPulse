"""
Pruebas de persistencia, caché y métricas agregadas para SentimentRepository y FinancialRAGService.
"""

from datetime import datetime, timedelta, timezone
import httpx
import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.database import Base
from app.models.repository import ArticleRepository
from app.models.sentiment_repository import SentimentRepository
from app.schemas.article import ArticleCreate
from app.schemas.sentiment import ArticleSentimentAnalysis, SentimentLabel, SentimentResult
from app.services.nlp.llm_client import LMStudioClient
from app.services.nlp.rag_service import FinancialRAGService
from tests.fixtures.llm_responses import (
    VALID_NEGATIVE_JSON,
    VALID_POSITIVE_JSON,
    make_chat_completion_payload,
)


@pytest_asyncio.fixture
async def seeded_session():
    """Base SQLite en memoria con dos noticias de ejemplo."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False, future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_maker = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async with session_maker() as session:
        repo = ArticleRepository(session)
        now = datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc)

        art1, _ = await repo.create_if_not_exists(
            ArticleCreate(
                title="Santander eleva dividendo y recompra acciones",
                content="El banco mejora sus previsiones de beneficio para el cierre anual.",
                url="https://es.finance.yahoo.com/noticias/san-dividendo-test.html",
                source="yahoo_finance",
                published_at=now,
                tickers=["SAN.MC"],
            )
        )
        art2, _ = await repo.create_if_not_exists(
            ArticleCreate(
                title="Repsol recorta estimaciones por caída del crudo",
                content="El descenso del precio del barril presiona los márgenes de refino.",
                url="https://es.investing.com/news/rep-crudo-test",
                source="investing",
                published_at=now - timedelta(days=1),
                tickers=["REP.MC"],
            )
        )
        yield session, art1, art2

    await engine.dispose()


@pytest.mark.asyncio
async def test_save_and_upsert_sentiment(seeded_session):
    """Verifica creación y actualización idempotente por (article_id, model_name)."""
    session, art1, _ = seeded_session
    repo = SentimentRepository(session)

    initial = ArticleSentimentAnalysis(
        article_id=art1.id,
        article_title=art1.title,
        article_url=art1.url,
        sentiment=SentimentResult(
            label=SentimentLabel.POSITIVO,
            score=0.65,
            confidence=0.80,
            reasoning="La mejora del dividendo impulsa la confianza del mercado.",
            affected_tickers=["SAN.MC"],
        ),
        model_name="llama-3.2-3b-instruct",
    )
    saved = await repo.save_analysis(initial)
    assert saved.id is not None
    assert await repo.count_analyses() == 1

    updated = ArticleSentimentAnalysis(
        article_id=art1.id,
        article_title=art1.title,
        article_url=art1.url,
        sentiment=SentimentResult(
            label=SentimentLabel.POSITIVO,
            score=0.82,
            confidence=0.91,
            reasoning="Revisión al alza tras confirmar el plan de recompra de acciones.",
            affected_tickers=["SAN.MC"],
        ),
        model_name="llama-3.2-3b-instruct",
    )
    upserted = await repo.save_analysis(updated)
    assert upserted.id == saved.id
    assert upserted.score == 0.82
    assert await repo.count_analyses() == 1


@pytest.mark.asyncio
async def test_summary_and_timeline_metrics(seeded_session):
    """Verifica filtros, resumen agregado y agrupación diaria de evolución temporal."""
    session, art1, art2 = seeded_session
    repo = SentimentRepository(session)

    await repo.save_analysis(
        ArticleSentimentAnalysis(
            article_id=art1.id,
            article_title=art1.title,
            article_url=art1.url,
            sentiment=SentimentResult(
                label=SentimentLabel.POSITIVO,
                score=0.80,
                confidence=0.90,
                reasoning="Catalizador positivo por retribución al accionista.",
                affected_tickers=["SAN.MC"],
            ),
            model_name="llama-3.2-3b-instruct",
        )
    )
    await repo.save_analysis(
        ArticleSentimentAnalysis(
            article_id=art2.id,
            article_title=art2.title,
            article_url=art2.url,
            sentiment=SentimentResult(
                label=SentimentLabel.NEGATIVO,
                score=-0.60,
                confidence=0.80,
                reasoning="Presión en márgenes por debilidad del crudo.",
                affected_tickers=["REP.MC"],
            ),
            model_name="llama-3.2-3b-instruct",
        )
    )

    summary_all = await repo.get_summary_metrics()
    assert summary_all["total_analyzed"] == 2
    assert summary_all["avg_score"] == 0.1
    assert summary_all["avg_confidence"] == 0.85
    assert summary_all["distribution"] == {"positivo": 1, "negativo": 1, "neutral": 0}

    summary_san = await repo.get_summary_metrics(ticker="san.mc")
    assert summary_san["total_analyzed"] == 1
    assert summary_san["avg_score"] == 0.8
    assert summary_san["distribution"] == {"positivo": 1, "negativo": 0, "neutral": 0}

    timeline = await repo.get_timeline_metrics()
    assert len(timeline) == 2
    assert timeline[0]["date"] == "2026-12-19"
    assert timeline[0]["negativo"] == 1
    assert timeline[1]["date"] == "2026-12-20"
    assert timeline[1]["positivo"] == 1


@pytest.mark.asyncio
async def test_rag_service_uses_sqlite_cache(seeded_session):
    """Comprueba que analyze_latest persiste en SQLite y evita re-invocar al LLM en caché."""
    session, _, _ = seeded_session
    llm_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal llm_calls
        llm_calls += 1
        content = VALID_POSITIVE_JSON if llm_calls == 1 else VALID_NEGATIVE_JSON
        return httpx.Response(200, json=make_chat_completion_payload(content))

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as mock_http:
        client = LMStudioClient(
            base_url="http://localhost:1234/v1",
            model_name="llama-3.2-3b-instruct",
            http_client=mock_http,
        )
        service = FinancialRAGService(llm_client=client)

        first_run = await service.analyze_latest(session, limit=2)
        assert len(first_run) == 2
        assert llm_calls == 2

        second_run = await service.analyze_latest(session, limit=2)
        assert len(second_run) == 2
        assert llm_calls == 2
