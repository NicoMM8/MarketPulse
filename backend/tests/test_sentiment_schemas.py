"""
Pruebas unitarias para esquemas Pydantic de análisis de sentimiento financiero (Issue #14).
Valida normalización de sinónimos, rangos de confianza y score, deduplicación de tickers
y serialización homogénea de respuestas analíticas y RAG.
"""

from datetime import datetime, timezone
import pytest
from pydantic import ValidationError

from app.schemas.sentiment import (
    ArticleSentimentAnalysis,
    RAGQueryResponse,
    SentimentLabel,
    SentimentResult,
)


def test_sentiment_result_valid_creation():
    """Comprueba la creación estándar de un resultado de sentimiento válido."""
    result = SentimentResult(
        label=SentimentLabel.POSITIVO,
        score=0.854,
        confidence=0.927,
        reasoning="La compañía superó las expectativas de ingresos trimestrales en un 15%.",
        affected_tickers=["san.mc", "SAN.MC", "  bbva.mc "]
    )

    assert result.label == "positivo"
    # Comprobamos redondeo a 2 decimales
    assert result.score == 0.85
    assert result.confidence == 0.93
    # Comprobamos normalización de tickers (mayúsculas, sin duplicados ni espacios)
    assert result.affected_tickers == ["SAN.MC", "BBVA.MC"]


@pytest.mark.parametrize("synonym,expected", [
    ("positive", "positivo"),
    ("alcista", "positivo"),
    ("bullish", "positivo"),
    ("negative", "negativo"),
    ("bajista", "negativo"),
    ("bearish", "negativo"),
    ("neutro", "neutral"),
    ("neutral", "neutral"),
])
def test_sentiment_label_synonym_normalization(synonym: str, expected: str):
    """Verifica que sinónimos y términos en inglés se mapean a las etiquetas oficiales en español."""
    result = SentimentResult(
        label=synonym,  # type: ignore[arg-type]
        score=0.1,
        confidence=0.8,
        reasoning="Análisis neutral de mercado sin catalizadores claros en la sesión.",
        affected_tickers=[]
    )
    assert result.label == expected


def test_sentiment_result_invalid_ranges():
    """Valida que scores o niveles de confianza fuera de los rangos válidos lancen ValidationError."""
    # Score mayor que 1.0
    with pytest.raises(ValidationError):
        SentimentResult(
            label=SentimentLabel.POSITIVO,
            score=1.5,
            confidence=0.9,
            reasoning="Texto de prueba con longitud suficiente para pasar la validación.",
        )

    # Score menor que -1.0
    with pytest.raises(ValidationError):
        SentimentResult(
            label=SentimentLabel.NEGATIVO,
            score=-1.2,
            confidence=0.9,
            reasoning="Texto de prueba con longitud suficiente para pasar la validación.",
        )

    # Confianza negativa o superior a 1.0
    with pytest.raises(ValidationError):
        SentimentResult(
            label=SentimentLabel.NEUTRAL,
            score=0.0,
            confidence=1.1,
            reasoning="Texto de prueba con longitud suficiente para pasar la validación.",
        )


def test_article_sentiment_analysis_schema():
    """Comprueba la envoltura de análisis sobre una noticia concreta de base de datos."""
    analysis = ArticleSentimentAnalysis(
        article_id=42,
        article_title="Iberdrola invertirá 10.000 millones en redes eléctricas",
        article_url="https://es.investing.com/news/iberdrola-inversion-2026",
        sentiment=SentimentResult(
            label=SentimentLabel.POSITIVO,
            score=0.75,
            confidence=0.88,
            reasoning="Plan de inversión sólido con visibilidad de flujo de caja a largo plazo.",
            affected_tickers=["IBE.MC"]
        ),
        model_name="llama-3.2-3b-instruct"
    )

    assert analysis.article_id == 42
    assert analysis.sentiment.score == 0.75
    assert analysis.model_name == "llama-3.2-3b-instruct"
    assert isinstance(analysis.analyzed_at, datetime)


def test_rag_query_response_schema():
    """Comprueba la estructura de respuesta para una consulta RAG agregada."""
    rag_response = RAGQueryResponse(
        query="¿Cuál es la perspectiva de Telefónica tras los últimos anuncios?",
        ticker="TEF.MC",
        articles_used=3,
        summary="Perspectiva moderadamente positiva apoyada en la reducción de deuda europea.",
        aggregate_sentiment=SentimentResult(
            label=SentimentLabel.POSITIVO,
            score=0.45,
            confidence=0.80,
            reasoning="Dos de las tres noticias recientes destacan catalizadores alcistas.",
            affected_tickers=["TEF.MC"]
        ),
        model_name="llama-3.2-3b-instruct"
    )

    assert rag_response.ticker == "TEF.MC"
    assert rag_response.articles_used == 3
    assert rag_response.aggregate_sentiment.label == "positivo"
