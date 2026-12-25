"""
Pruebas de integración extremo a extremo de la API REST con AsyncClient y Mocks (Issue #26).
Cubre casos borde (502, 503, ?force=true, filtros por fechas/etiquetas) y flujo completo.
"""

from datetime import datetime, timedelta, timezone
import httpx
import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.api.health import get_llm_client
from app.api.scraper import get_ingestion_pipeline
from app.api.sentiment import get_rag_service
from app.core.database import Base, get_db
from app.main import create_app
from app.schemas.article import ArticleCreate
from app.services.nlp.llm_client import LMStudioClient
from app.services.nlp.rag_service import FinancialRAGService
from app.services.scraper.base import BaseScraper
from app.services.scraper.pipeline import NewsIngestionPipeline
from tests.fixtures.llm_responses import (
    MALFORMED_TEXT_RESPONSE,
    VALID_NEGATIVE_JSON,
    VALID_POSITIVE_JSON,
    make_chat_completion_payload,
)


class _MockScraper(BaseScraper):
    """Scraper en memoria para simular ingestión real desde la API."""

    def __init__(self, source_name: str, items: list[ArticleCreate]):
        super().__init__(source_name=source_name, base_url="https://example.com")
        self._items = items

    async def fetch_articles(self, limit: int = 20) -> list[ArticleCreate]:
        return self._items[:limit]


@pytest_asyncio.fixture
async def e2e_client():
    """Cliente ASGI completo con SQLite en memoria y mocks configurables."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False, future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_maker = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)
    now = datetime(2026, 12, 24, 10, 0, tzinfo=timezone.utc)

    sample_articles = [
        ArticleCreate(
            title="Santander acelera su crecimiento en banca minorista",
            content="El grupo financiero mejora su margen de intereses y la rentabilidad sobre capital.",
            url="https://es.finance.yahoo.com/noticias/san-e2e-1.html",
            source="yahoo_finance",
            published_at=now,
            tickers=["SAN.MC"],
        ),
        ArticleCreate(
            title="Telefónica afronta presión competitiva en fibra",
            content="Los analistas revisan a la baja el flujo de caja libre por mayor inversión en red.",
            url="https://es.investing.com/news/tef-e2e-2",
            source="investing",
            published_at=now - timedelta(days=2),
            tickers=["TEF.MC"],
        ),
    ]

    state = {"mode": "ok", "llm_calls": 0}

    def lm_handler(request: httpx.Request) -> httpx.Response:
        if state["mode"] == "offline":
            raise httpx.ConnectError("LM Studio apagado", request=request)
        if request.url.path.endswith("/models"):
            return httpx.Response(200, json={"data": [{"id": "llama-3.2-3b-instruct"}]})

        state["llm_calls"] += 1
        if state["mode"] == "malformed":
            return httpx.Response(200, json=make_chat_completion_payload(MALFORMED_TEXT_RESPONSE))
        if state["mode"] == "negative":
            return httpx.Response(200, json=make_chat_completion_payload(VALID_NEGATIVE_JSON))
        if state["mode"] == "alternate" and state["llm_calls"] % 2 == 0:
            return httpx.Response(200, json=make_chat_completion_payload(VALID_NEGATIVE_JSON))
        return httpx.Response(200, json=make_chat_completion_payload(VALID_POSITIVE_JSON))

    mock_http = httpx.AsyncClient(transport=httpx.MockTransport(lm_handler))
    lm_client = LMStudioClient(http_client=mock_http)
    rag_service = FinancialRAGService(llm_client=lm_client)
    pipeline = NewsIngestionPipeline(scrapers=[_MockScraper("yahoo_finance", sample_articles)])

    app = create_app()

    async def override_get_db():
        async with session_maker() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_llm_client] = lambda: lm_client
    app.dependency_overrides[get_rag_service] = lambda: rag_service
    app.dependency_overrides[get_ingestion_pipeline] = lambda: pipeline

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        yield client, state, now

    await mock_http.aclose()
    await engine.dispose()


@pytest.mark.asyncio
async def test_e2e_scrape_analyze_metrics_and_rag_flow(e2e_client):
    """Flujo completo: scraping -> listado/filtros -> análisis -> métricas -> consulta RAG."""
    client, state, now = e2e_client

    r_scrape = await client.post("/api/v1/scraper/run", json={"limit": 10})
    assert r_scrape.status_code == 200
    assert r_scrape.json()["new_inserted"] == 2

    # Filtro por rango de fechas (solo la noticia más reciente)
    date_from = (now - timedelta(hours=12)).isoformat()
    r_filtered = await client.get("/api/v1/articles", params={"date_from": date_from})
    assert r_filtered.status_code == 200
    assert len(r_filtered.json()["items"]) == 1
    assert r_filtered.json()["items"][0]["tickers"] == ["SAN.MC"]

    # Análisis por lotes (alternando positivo/negativo) y verificación de métricas
    state["mode"] = "alternate"
    r_batch = await client.post("/api/v1/sentiment/analyze-latest", params={"limit": 2})
    assert r_batch.status_code == 200
    assert len(r_batch.json()) == 2
    assert state["llm_calls"] == 2

    r_metrics = await client.get("/api/v1/sentiment/metrics", params={"ticker": "SAN.MC"})
    assert r_metrics.status_code == 200
    assert r_metrics.json()["total_analyzed"] == 1

    # Consulta RAG sobre Santander
    r_rag = await client.post(
        "/api/v1/rag/query",
        json={"query": "¿Cómo evoluciona Santander?", "ticker": "SAN.MC"},
    )
    assert r_rag.status_code == 200
    assert r_rag.json()["articles_used"] == 1


@pytest.mark.asyncio
async def test_force_reanalysis_and_error_status_codes(e2e_client):
    """Verifica ?force=true, estado offline en /health y errores 502/503 en inferencia."""
    client, state, _ = e2e_client

    await client.post("/api/v1/scraper/run", json={"limit": 1})

    # Primer análisis (positivo)
    r1 = await client.post("/api/v1/sentiment/analyze/1")
    assert r1.status_code == 200
    assert r1.json()["sentiment"]["label"] == "positivo"
    assert state["llm_calls"] == 1

    # Sin force usa caché
    state["mode"] = "negative"
    r_cached = await client.post("/api/v1/sentiment/analyze/1")
    assert r_cached.status_code == 200
    assert r_cached.json()["sentiment"]["label"] == "positivo"
    assert state["llm_calls"] == 1

    # Con force=true recalcula y actualiza en SQLite
    r_forced = await client.post("/api/v1/sentiment/analyze/1", params={"force": True})
    assert r_forced.status_code == 200
    assert r_forced.json()["sentiment"]["label"] == "negativo"
    assert state["llm_calls"] == 2

    # Respuesta malformada del LLM -> 502 Bad Gateway
    state["mode"] = "malformed"
    r_502 = await client.post("/api/v1/sentiment/analyze/1", params={"force": True})
    assert r_502.status_code == 502

    r_rag_502 = await client.post(
        "/api/v1/rag/query",
        json={"query": "Situación de Santander", "ticker": "SAN.MC"},
    )
    assert r_rag_502.status_code == 502

    # LM Studio caído -> /health reporta offline y análisis devuelve 503
    state["mode"] = "offline"
    r_health = await client.get("/api/v1/health")
    assert r_health.status_code == 200
    assert r_health.json()["lm_studio"] == "offline"

    r_503 = await client.post("/api/v1/sentiment/analyze/1", params={"force": True})
    assert r_503.status_code == 503
