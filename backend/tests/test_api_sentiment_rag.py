"""
Pruebas de integración para los endpoints /api/v1/sentiment/* y /api/v1/rag/query.
"""

from datetime import datetime, timedelta, timezone
import httpx
import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.api.sentiment import get_rag_service
from app.core.database import Base, get_db
from app.main import create_app
from app.models.repository import ArticleRepository
from app.schemas.article import ArticleCreate
from app.services.nlp.llm_client import LMStudioClient
from app.services.nlp.rag_service import FinancialRAGService
from tests.fixtures.llm_responses import (
    VALID_NEGATIVE_JSON,
    VALID_POSITIVE_JSON,
    make_chat_completion_payload,
)


@pytest_asyncio.fixture
async def sentiment_api_client():
    """Cliente FastAPI con SQLite en memoria y contador de llamadas al LLM mockeado."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False, future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_maker = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async with session_maker() as seed_session:
        repo = ArticleRepository(seed_session)
        now = datetime(2026, 12, 22, 10, 0, tzinfo=timezone.utc)
        await repo.create_if_not_exists(
            ArticleCreate(
                title="Santander mejora dividendo tras resultados récord",
                content="La entidad financiera supera previsiones de beneficio en Europa y Latinoamérica.",
                url="https://es.finance.yahoo.com/noticias/san-sent-api.html",
                source="yahoo_finance",
                published_at=now,
                tickers=["SAN.MC"],
            )
        )
        await repo.create_if_not_exists(
            ArticleCreate(
                title="Repsol recorta previsiones por caída del crudo",
                content="El descenso del precio del barril presiona los márgenes del grupo energético.",
                url="https://es.investing.com/news/rep-sent-api",
                source="investing",
                published_at=now - timedelta(days=1),
                tickers=["REP.MC"],
            )
        )

    state = {"llm_calls": 0, "fail_connect": False}

    def lm_handler(request: httpx.Request) -> httpx.Response:
        if state["fail_connect"]:
            raise httpx.ConnectError("LM Studio offline", request=request)
        state["llm_calls"] += 1
        payload = VALID_POSITIVE_JSON if state["llm_calls"] % 2 == 1 else VALID_NEGATIVE_JSON
        return httpx.Response(200, json=make_chat_completion_payload(payload))

    mock_http = httpx.AsyncClient(transport=httpx.MockTransport(lm_handler))
    rag_service = FinancialRAGService(llm_client=LMStudioClient(http_client=mock_http))

    app = create_app()

    async def override_get_db():
        async with session_maker() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_rag_service] = lambda: rag_service

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        yield client, state

    await mock_http.aclose()
    await engine.dispose()


@pytest.mark.asyncio
async def test_analyze_article_caches_result_and_handles_404(sentiment_api_client):
    """Analiza un artículo, verifica caché en SQLite en la segunda llamada y 404 si no existe."""
    client, state = sentiment_api_client

    r1 = await client.post("/api/v1/sentiment/analyze/1")
    assert r1.status_code == 200
    assert r1.json()["article_id"] == 1
    assert state["llm_calls"] == 1

    r2 = await client.post("/api/v1/sentiment/analyze/1")
    assert r2.status_code == 200
    assert state["llm_calls"] == 1

    r404 = await client.post("/api/v1/sentiment/analyze/9999")
    assert r404.status_code == 404


@pytest.mark.asyncio
async def test_analyze_latest_and_metrics_endpoints(sentiment_api_client):
    """Ejecuta análisis por lotes y consulta /analyses, /metrics y /timeline."""
    client, state = sentiment_api_client

    resp_batch = await client.post("/api/v1/sentiment/analyze-latest", params={"limit": 2})
    assert resp_batch.status_code == 200
    assert len(resp_batch.json()) == 2
    assert state["llm_calls"] == 2

    resp_list = await client.get("/api/v1/sentiment/analyses")
    assert resp_list.status_code == 200
    assert len(resp_list.json()) == 2

    resp_metrics = await client.get("/api/v1/sentiment/metrics")
    assert resp_metrics.status_code == 200
    metrics = resp_metrics.json()
    assert metrics["total_analyzed"] == 2
    assert metrics["distribution"]["positivo"] == 1
    assert metrics["distribution"]["negativo"] == 1

    resp_timeline = await client.get("/api/v1/sentiment/timeline")
    assert resp_timeline.status_code == 200
    timeline = resp_timeline.json()
    assert len(timeline) == 2
    assert timeline[0]["date"] == "2026-12-21"
    assert timeline[1]["date"] == "2026-12-22"


@pytest.mark.asyncio
async def test_rag_query_endpoint_and_503_when_offline(sentiment_api_client):
    """Verifica /api/v1/rag/query con evidencia, sin evidencia y error 503 si LM Studio cae."""
    client, state = sentiment_api_client

    resp_ok = await client.post(
        "/api/v1/rag/query",
        json={"query": "¿Cómo evoluciona Santander?", "ticker": "san.mc"},
    )
    assert resp_ok.status_code == 200
    data = resp_ok.json()
    assert data["ticker"] == "SAN.MC"
    assert data["articles_used"] == 1
    assert state["llm_calls"] == 1

    resp_empty = await client.post(
        "/api/v1/rag/query",
        json={"query": "¿Qué pasa con Telefónica?", "ticker": "TEF.MC"},
    )
    assert resp_empty.status_code == 200
    assert resp_empty.json()["articles_used"] == 0
    assert state["llm_calls"] == 1

    state["fail_connect"] = True
    resp_503 = await client.post(
        "/api/v1/rag/query",
        json={"query": "¿Cómo evoluciona Santander?", "ticker": "SAN.MC"},
    )
    assert resp_503.status_code == 503
