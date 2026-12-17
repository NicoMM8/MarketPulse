"""
Script ejecutable de consola para probar el núcleo NLP y consultas RAG contra LM Studio.
Permite comprobar la conexión con el modelo local, analizar las últimas noticias en SQLite
o lanzar consultas libres en lenguaje natural sobre uno o varios valores.

Uso:
    python run_nlp.py --check
    python run_nlp.py --latest 5
    python run_nlp.py --ticker SAN.MC --limit 5
    python run_nlp.py --query "¿Cómo va Santander con la recompra de acciones?"
"""

import argparse
import asyncio
import logging
import os
import sys
from pathlib import Path
from typing import Optional

# Añadimos la raíz del backend al path para poder importar app.*
sys.path.insert(0, str(Path(__file__).parent))

from app.core.database import async_session_factory
from app.schemas.sentiment import ArticleSentimentAnalysis, RAGQueryResponse, SentimentResult
from app.services.nlp.llm_client import LLMClientError, LMStudioClient
from app.services.nlp.rag_service import FinancialRAGService

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("marketpulse.cli.nlp")

# Códigos ANSI básicos para resaltar resultados en terminal Windows/Unix
_ANSI_RESET = "\033[0m"
_ANSI_BOLD = "\033[1m"
_ANSI_DIM = "\033[2m"
_LABEL_COLORS = {
    "positivo": "\033[92m",  # Verde
    "negativo": "\033[91m",  # Rojo
    "neutral": "\033[93m",   # Amarillo
}


def _supports_color(no_color_flag: bool) -> bool:
    """Habilita secuencias ANSI en Windows si la salida es interactiva y no se desactivaron."""
    if no_color_flag or not sys.stdout.isatty():
        return False
    if os.name == "nt":
        os.system("")
    return True


def _format_sentiment_badge(sentiment: SentimentResult, use_color: bool) -> str:
    """Formatea etiqueta, score firmado y confianza porcentual."""
    label_str = str(sentiment.label).upper()
    metrics = f"(score: {sentiment.score:+.2f} | confianza: {sentiment.confidence * 100:.0f}%)"
    if not use_color:
        return f"[{label_str}] {metrics}"

    color = _LABEL_COLORS.get(str(sentiment.label).lower(), "")
    return f"{_ANSI_BOLD}{color}[{label_str}]{_ANSI_RESET} {metrics}"


def print_rag_report(response: RAGQueryResponse, use_color: bool = True) -> None:
    """Imprime un informe legible de consola para una consulta RAG."""
    tickers_str = ", ".join(response.aggregate_sentiment.affected_tickers) or "Ninguno identificado"
    badge = _format_sentiment_badge(response.aggregate_sentiment, use_color)

    print("\n" + "=" * 68)
    print("           CONSULTA RAG DE SENTIMIENTO — MARKETPULSE")
    print("=" * 68)
    print(f"  • Consulta:          {response.query}")
    print(f"  • Ticker objetivo:   {response.ticker or 'Búsqueda abierta'}")
    print(f"  • Noticias usadas:   {response.articles_used}")
    print(f"  • Modelo local:      {response.model_name}")
    print("-" * 68)
    print(f"  • Resultado:         {badge}")
    print(f"  • Tickers afectados: {tickers_str}")
    print(f"  • Justificación:     {response.summary}")
    print("=" * 68 + "\n")


def print_batch_report(analyses: list[ArticleSentimentAnalysis], use_color: bool = True) -> None:
    """Imprime un resumen tabulado de análisis individuales sobre las últimas noticias."""
    print("\n" + "=" * 68)
    print("         ANÁLISIS DE ÚLTIMAS NOTICIAS — MARKETPULSE")
    print("=" * 68)

    for idx, item in enumerate(analyses, start=1):
        badge = _format_sentiment_badge(item.sentiment, use_color)
        tickers_str = ", ".join(item.sentiment.affected_tickers) or "N/A"
        print(f"  [{idx}] {item.article_title}")
        print(f"      Sentimiento: {badge}")
        print(f"      Tickers:     {tickers_str}")
        print(f"      Motivo:      {item.sentiment.reasoning}")
        if idx < len(analyses):
            print("-" * 68)

    print("=" * 68 + "\n")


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
        "--query",
        type=str,
        default=None,
        help="Pregunta en lenguaje natural para el módulo RAG (puede combinarse con --ticker).",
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
    parser.add_argument(
        "--no-color",
        action="store_true",
        help="Desactiva los colores ANSI en la salida de terminal.",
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
    use_color = _supports_color(args.no_color)
    client = LMStudioClient(model_name=args.model)

    if not await verify_lm_studio(client):
        return 1

    if args.check:
        return 0

    rag_service = FinancialRAGService(llm_client=client)
    source_filter: Optional[str] = None if args.source == "all" else args.source

    try:
        async with async_session_factory() as session:
            if args.ticker or args.query:
                rag_query = args.query or (
                    f"¿Cuál es el sentimiento y situación reciente de {args.ticker.upper()} según las noticias?"
                )
                response = await rag_service.query_market_sentiment(
                    session=session,
                    query=rag_query,
                    ticker=args.ticker,
                    source=source_filter,
                    max_articles=args.limit,
                )
                print_rag_report(response, use_color=use_color)
            else:
                analyses = await rag_service.analyze_latest(
                    session=session,
                    limit=args.latest,
                    source=source_filter,
                )
                if not analyses:
                    logger.info("No se encontraron artículos en base de datos para analizar.")
                    return 0
                print_batch_report(analyses, use_color=use_color)
    except LLMClientError as exc:
        logger.error("Error durante la inferencia con LM Studio: %s", exc)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
