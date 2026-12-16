"""
Pruebas de integración para el servicio RAG financiero y recuperación en SQLite (Issue #18).
Verifica el flujo completo: búsqueda en ArticleRepository -> construcción de contexto ->
inferencia simulada con LMStudioClient -> validación en RAGQueryResponse.
"""

from datetime import datetime, timedelta, timezone
import json
import httpx
import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.core.database import Base
from app.models.repository import ArticleRepository
from app.schemas.article import ArticleCreate
from app.services.nlp.llm_client import LLMConnectionError, LMStudioClient
from app.services.nlp.rag_service import FinancialRAGService
from tests.fixtures.llm_responses import (
    MALFORMED_TEXT_RESPONSE,
    MARKDOWN_WRAPPED_JSON,
    VALID_NEGATIVE_JSON,
    VALID_POSITIVE_JSON,
    make_chat_completion_payload,
)


@pytest_asyncio.fixture
async def seeded_session():
    """Crea una base SQLite en memoria con noticias de ejemplo de varios tickers y fechas."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False, future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_maker = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async with session_maker() as session:
        repo = ArticleRepository(session)
        now = datetime.now(timezone.utc)

        samples = [
            ArticleCreate(
                title="Banco Santander anuncia nueva recompra de acciones por 1.500 millones",
                content="La entidad refuerza la retribución al accionista tras mejorar su margen neto en Europa.",
                url="https://es.finance.yahoo.com/noticias/santander-recompra-rag.html",
                source="yahoo_finance",
                published_at=now,
                tickers=["SAN.MC"],
            ),
            ArticleCreate(
                title="Santander eleva su previsión de rentabilidad sobre capital tangible",
                content="El equipo directivo espera mantener la eficiencia operativa durante el próximo ejercicio.",
                url="https://es.investing.com/news/santander-rentabilidad-rag",
                source="investing",
                published_at=now - timedelta(hours=6),
                tickers=["SAN.MC"],
            ),
            ArticleCreate(
                title="Inditex amplía su centro logístico textil en Zaragoza",
                content="La inversión operativa busca agilizar envíos en el mercado europeo sin impacto en deuda.",
                url="https://es.finance.yahoo.com/noticias/inditex-logistica-rag.html",
                source="yahoo_finance",
                published_at=now - timedelta(days=3),
                tickers=["ITX.MC"],
            ),
        ]
        for item in samples:
            await repo.create_if_not_exists(item)

        yield session

    await engine.dispose()


@pytest.mark.asyncio
async def test_rag_query_retrieves_only_relevant_ticker_and_parses_json(seeded_session: AsyncSession):
    """Comprueba que el RAG recupera las noticias de SAN.MC, omite ITX.MC y devuelve RAGQueryResponse."""
    captured_prompts: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        captured_prompts.append(body["messages"][-1]["content"])
        return httpx.Response(200, json=make_chat_completion_payload(VALID_POSITIVE_JSON))

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as mock_http:
        rag = FinancialRAGService(llm_client=LMStudioClient(http_client=mock_http))
        result = await rag.query_market_sentiment(
            session=seeded_session,
            query="¿Cómo afecta la recompra de acciones a Santander?",
            ticker="san.mc",
        )

    assert result.ticker == "SAN.MC"
    assert result.articles_used == 2
    assert result.aggregate_sentiment.label == "positivo"
    assert result.aggregate_sentiment.score == 0.82
    assert "Santander" in captured_prompts[0]
    assert "Zaragoza" not in captured_prompts[0]


@pytest.mark.asyncio
async def test_rag_query_without_db_evidence_skips_llm(seeded_session: AsyncSession):
    """Si no existen noticias en SQLite para el activo, no llama al modelo y evita alucinaciones."""
    llm_calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal llm_calls
        llm_calls += 1
        return httpx.Response(200, json=make_chat_completion_payload(VALID_POSITIVE_JSON))

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as mock_http:
        rag = FinancialRAGService(llm_client=LMStudioClient(http_client=mock_http))
        result = await rag.query_market_sentiment(
            session=seeded_session,
            query="¿Qué opinas de Apple hoy?",
            ticker="AAPL",
        )

    assert llm_calls == 0
    assert result.articles_used == 0
    assert result.aggregate_sentiment.label == "neutral"
    assert result.aggregate_sentiment.confidence == 0.0
    assert result.aggregate_sentiment.affected_tickers == ["AAPL"]


@pytest.mark.asyncio
async def test_rag_query_ticker_fallback_when_keywords_do_not_match(seeded_session: AsyncSession):
    """Si la pregunta no coincide en texto literal pero indica ticker, recupera las últimas del ticker."""
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=make_chat_completion_payload(MARKDOWN_WRAPPED_JSON))

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as mock_http:
        rag = FinancialRAGService(llm_client=LMStudioClient(http_client=mock_http))
        result = await rag.query_market_sentiment(
            session=seeded_session,
            query="Resumen bursátil general",
            ticker="SAN.MC",
        )

    assert result.articles_used == 2
    assert result.aggregate_sentiment.label == "positivo"


@pytest.mark.asyncio
async def test_analyze_latest_skips_bad_json_but_propagates_connection_error(seeded_session: AsyncSession):
    """analyze_latest omite un JSON mal formado individual, pero corta si LM Studio cae."""
    responses = iter([
        httpx.Response(200, json=make_chat_completion_payload(MALFORMED_TEXT_RESPONSE)),
        httpx.Response(200, json=make_chat_completion_payload(VALID_NEGATIVE_JSON)),
    ])

    def handler_mixed(request: httpx.Request) -> httpx.Response:
        return next(responses)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler_mixed)) as mock_http:
        rag = FinancialRAGService(llm_client=LMStudioClient(http_client=mock_http))
        results = await rag.analyze_latest(session=seeded_session, limit=2)

    assert len(results) == 1
    assert results[0].sentiment.label == "negativo"

    def handler_down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("Connection refused", request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler_down)) as mock_http:
        rag_down = FinancialRAGService(llm_client=LMStudioClient(http_client=mock_http))
        with pytest.raises(LLMConnectionError):
            await rag_down.analyze_latest(session=seeded_session, limit=2)


@pytest.mark.asyncio
async def test_repository_date_and_keyword_filters(seeded_session: AsyncSession):
    """Verifica el filtrado por rango de fechas y búsqueda textual de ArticleRepository."""
    repo = ArticleRepository(seeded_session)
    cutoff = datetime.now(timezone.utc) - timedelta(days=1)

    recent = await repo.list_articles(date_from=cutoff)
    assert len(recent) == 2

    logistica = await repo.search_for_rag(query="logística Zaragoza", source="yahoo_finance")
    assert len(logistica) == 1
    assert logistica[0].tickers == ["ITX.MC"]
