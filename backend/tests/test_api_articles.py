"""
Pruebas de integración para los endpoints /api/v1/health y /api/v1/articles.
"""

from datetime import datetime, timedelta, timezone
import httpx
import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.api.health import get_llm_client
from app.core.database import Base, get_db
from app.main import create_app
from app.models.repository import ArticleRepository
from app.schemas.article import ArticleCreate
from app.services.nlp.llm_client import LMStudioClient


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
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_llm_client] = lambda: LMStudioClient(http_client=mock_http)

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
