"""
Script ejecutable de consola para probar el núcleo NLP y consultas RAG contra LM Studio.
Permite comprobar la conexión con el modelo local, analizar las últimas noticias en SQLite
o consultar el sentimiento agregado de un valor concreto.

Uso:
    python run_nlp.py --check
    python run_nlp.py --latest 5
    python run_nlp.py --ticker SAN.MC --limit 5
"""

import argparse
import asyncio
import logging
import sys
from pathlib import Path
from typing import Optional

# Añadimos la raíz del backend al path para poder importar app.*
sys.path.insert(0, str(Path(__file__).parent))

from app.core.database import async_session_factory
from app.services.nlp.llm_client import LLMClientError, LMStudioClient
from app.services.nlp.rag_service import FinancialRAGService

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("marketpulse.cli.nlp")


def parse_args() -> argparse.Namespace:
    """Configura y parsea los argumentos de línea de comandos para el módulo NLP."""
    parser = argparse.ArgumentParser(
        description="MarketPulse CLI — Análisis de sentimiento financiero con LLM local (RAG)."
    )

    parser.add_argument(
        "--check",
        action="store_true",
        help="Comprueba si el servidor local de LM Studio responde y lista los modelos cargados.",
    )
    parser.add_argument(
        "--ticker",
        type=str,
        default=None,
        help="Analiza mediante RAG las noticias almacenadas para un ticker (ej. SAN.MC).",
    )
    parser.add_argument(
        "--latest",
        type=int,
        default=5,
        help="Número de noticias recientes a analizar individualmente (por defecto: 5).",
    )
    parser.add_argument(
        "--source",
        choices=["all", "yahoo_finance", "investing"],
        default="all",
        help="Filtra noticias por portal de procedencia (por defecto: all).",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=5,
        help="Máximo de artículos de contexto a recuperar en modo RAG (por defecto: 5).",
    )
    parser.add_argument(
        "--model",
        type=str,
        default=None,
        help="Sobrescribe el identificador del modelo cargado en LM Studio.",
    )

    return parser.parse_args()


async def verify_lm_studio(client: LMStudioClient) -> bool:
    """Comprueba la disponibilidad de LM Studio e informa al usuario si está apagado."""
    is_up = await client.check_health()
    if not is_up:
        logger.error(
            "LM Studio no responde en %s. Abre LM Studio, carga un modelo y pulsa 'Start Server'.",
            client.base_url,
        )
        return False

    try:
        models = await client.list_models()
        logger.info("LM Studio activo en %s. Modelos disponibles: %s", client.base_url, models or ["(ninguno cargado)"])
    except LLMClientError as exc:
        logger.warning("LM Studio respondió al ping pero no se pudieron listar modelos: %s", exc)
    return True


async def main() -> int:
    args = parse_args()
    client = LMStudioClient(model_name=args.model)

    if not await verify_lm_studio(client):
        return 1

    if args.check:
        return 0

    rag_service = FinancialRAGService(llm_client=client)
    source_filter: Optional[str] = None if args.source == "all" else args.source

    async with async_session_factory() as session:
        if args.ticker:
            default_query = f"¿Cuál es el sentimiento y situación reciente de {args.ticker.upper()} según las noticias?"
            response = await rag_service.query_market_sentiment(
                session=session,
                query=default_query,
                ticker=args.ticker,
                source=source_filter,
                max_articles=args.limit,
            )
            print(f"\n[{response.ticker}] Noticias usadas: {response.articles_used}")
            print(f"Sentimiento: {response.aggregate_sentiment.label.upper()} (score={response.aggregate_sentiment.score}, conf={response.aggregate_sentiment.confidence})")
            print(f"Resumen: {response.summary}\n")
        else:
            analyses = await rag_service.analyze_latest(
                session=session,
                limit=args.latest,
                source=source_filter,
            )
            if not analyses:
                logger.info("No se encontraron artículos en base de datos para analizar.")
                return 0

            for item in analyses:
                print(f"\n- {item.article_title}")
                print(f"  Sentimiento: {item.sentiment.label.upper()} (score={item.sentiment.score}, conf={item.sentiment.confidence})")
                print(f"  Motivo: {item.sentiment.reasoning}")

    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
