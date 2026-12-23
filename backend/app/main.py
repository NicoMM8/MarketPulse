"""
Punto de entrada de la aplicación FastAPI para MarketPulse.
Configura el ciclo de vida de la base de datos, CORS y el enrutador REST v1.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import api_router
from app.core.config import settings
from app.core.database import init_db


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Inicializa las tablas en SQLite al arrancar el servidor."""
    await init_db()
    yield


def create_app() -> FastAPI:
    """Construye y configura la instancia principal de FastAPI."""
    application = FastAPI(
        title=settings.PROJECT_NAME,
        version=settings.VERSION,
        description=(
            "API REST de inteligencia financiera y análisis de sentimiento "
            "basada en extracción de noticias y RAG local con LM Studio."
        ),
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:3000",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(api_router)
    return application


app = create_app()
