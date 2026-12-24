"""
Pruebas de integración para los endpoints /api/v1/health y /api/v1/articles.
"""

from datetime import datetime, timedelta, timezone
import httpx
import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.api.health import get_llm_client
from app.api.scraper import get_ingestion_pipeline
from app.core.database import Base, get_db
from app.main import create_app
from app.models.repository import ArticleRepository
from app.schemas.article import ArticleCreate
from app.services.nlp.llm_client import LMStudioClient
from app.services.scraper.base import BaseScraper
from app.services.scraper.pipeline import NewsIngestionPipeline


class _DummyScraper(BaseScraper):
    """Scraper simulado para probar POST /api/v1/scraper/run sin red."""

    def __init__(self, source_name: str, items: list[ArticleCreate]):
        super().__init__(source_name=source_name, base_url="https://example.com")
        self._items = items

    async def fetch_articles(self, limit: int = 20) -> list[ArticleCreate]:
        return self._items[:limit]


@pytest_asyncio.fixture
async def api_client():
    """Cliente HTTP asíncrono contra FastAPI usando SQLite en memoria y LLM mockeado."""
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", echo=False, future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    session_maker = async_sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False)

    async with session_maker() as seed_session:
        repo = ArticleRepository(seed_session)
        now = datetime(2026, 12, 22, 12, 0, tzinfo=timezone.utc)
        await repo.create_if_not_exists(
            ArticleCreate(
                title="Santander mejora margen en Europa",
                content="La entidad financiera registra un avance sólido en ingresos recurrentes.",
                url="https://es.finance.yahoo.com/noticias/san-api-test.html",
                source="yahoo_finance",
                published_at=now,
                tickers=["SAN.MC"],
            )
        )
        await repo.create_if_not_exists(
            ArticleCreate(
                title="Inditex abre nuevas tiendas insignia",
                content="El grupo textil expande su presencia comercial en mercados clave.",
                url="https://es.investing.com/news/itx-api-test",
                source="investing",
                published_at=now - timedelta(hours=5),
                tickers=["ITX.MC"],
            )
        )

    app = create_app()

    async def override_get_db():
        async with session_maker() as session:
            yield session

    def lm_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": [{"id": "llama-3.2-3b-instruct"}]})

    mock_http = httpx.AsyncClient(transport=httpx.MockTransport(lm_handler))
    dummy_article = ArticleCreate(
        title="BBVA impulsa su banca digital en España",
        content="La entidad amplía servicios móviles para clientes particulares y pymes.",
        url="https://es.finance.yahoo.com/noticias/bbva-digital-api.html",
        source="yahoo_finance",
        published_at=datetime(2026, 12, 23, 9, 0, tzinfo=timezone.utc),
        tickers=["BBVA.MC"],
    )
    dummy_pipeline = NewsIngestionPipeline(
        scrapers=[_DummyScraper("yahoo_finance", [dummy_article])]
    )

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_llm_client] = lambda: LMStudioClient(http_client=mock_http)
    app.dependency_overrides[get_ingestion_pipeline] = lambda: dummy_pipeline

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://testserver",
    ) as client:
        yield client

    await mock_http.aclose()
    await engine.dispose()


@pytest.mark.asyncio
async def test_health_endpoint(api_client: httpx.AsyncClient):
    """Comprueba que /api/v1/health devuelve estado operativo y conteos."""
    response = await api_client.get("/api/v1/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["database"] == "ok"
    assert data["lm_studio"] == "online"
    assert data["articles_count"] == 2
    assert data["analyses_count"] == 0


@pytest.mark.asyncio
async def test_list_articles_and_filters(api_client: httpx.AsyncClient):
    """Verifica listado paginado y filtros por source y ticker."""
    resp_all = await api_client.get("/api/v1/articles")
    assert resp_all.status_code == 200
    body = resp_all.json()
    assert body["total"] == 2
    assert len(body["items"]) == 2

    resp_source = await api_client.get("/api/v1/articles", params={"source": "investing"})
    assert resp_source.status_code == 200
    assert len(resp_source.json()["items"]) == 1
    assert resp_source.json()["items"][0]["source"] == "investing"

    resp_ticker = await api_client.get("/api/v1/articles", params={"ticker": "san.mc"})
    assert resp_ticker.status_code == 200
    items = resp_ticker.json()["items"]
    assert len(items) == 1
    assert "SAN.MC" in items[0]["tickers"]


@pytest.mark.asyncio
async def test_get_article_detail_and_not_found(api_client: httpx.AsyncClient):
    """Verifica obtención por ID existente y error 404 para ID inexistente."""
    resp_ok = await api_client.get("/api/v1/articles/1")
    assert resp_ok.status_code == 200
    assert resp_ok.json()["id"] == 1

    resp_404 = await api_client.get("/api/v1/articles/9999")
    assert resp_404.status_code == 404


@pytest.mark.asyncio
async def test_list_tickers_endpoint(api_client: httpx.AsyncClient):
    """Comprueba que /api/v1/articles/tickers devuelve los tickers ordenados sin duplicados."""
    resp = await api_client.get("/api/v1/articles/tickers")
    assert resp.status_code == 200
    assert resp.json() == ["ITX.MC", "SAN.MC"]


@pytest.mark.asyncio
async def test_run_scraper_endpoint_and_invalid_source(api_client: httpx.AsyncClient):
    """Verifica ejecución del scraper desde API, idempotencia y error 400 con fuente desconocida."""
    r1 = await api_client.post("/api/v1/scraper/run", json={"limit": 5})
    assert r1.status_code == 200
    body = r1.json()
    assert body["total_scraped"] == 1
    assert body["new_inserted"] == 1
    assert body["tickers_detected"] == ["BBVA.MC"]

    r2 = await api_client.post(
        "/api/v1/scraper/run",
        json={"source": "yahoo_finance", "limit": 5},
    )
    assert r2.status_code == 200
    assert r2.json()["duplicates_skipped"] == 1

    r_bad = await api_client.post(
        "/api/v1/scraper/run",
        json={"source": "fuente_inexistente", "limit": 5},
    )
    assert r_bad.status_code == 400
