"""
Esquemas de validación para el análisis de sentimiento financiero y RAG (Issue #14).
Define las estructuras de datos devueltas por el modelo de lenguaje local (LM Studio).
Garantiza tipado estricto, normalización de etiquetas y validación de rangos numéricos.
"""

from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class SentimentLabel(str, Enum):
    """Categorías cualitativas de impacto en mercado financiero."""
    POSITIVO = "positivo"
    NEGATIVO = "negativo"
    NEUTRAL = "neutral"

    @classmethod
    def _missing_(cls, value: object):
        """Permite mapear variantes comunes en inglés o mayúsculas a las etiquetas en español."""
        if isinstance(value, str):
            val_clean = value.strip().lower()
            mapping = {
                "positive": cls.POSITIVO,
                "positivo": cls.POSITIVO,
                "alcista": cls.POSITIVO,
                "bullish": cls.POSITIVO,
                "negative": cls.NEGATIVO,
                "negativo": cls.NEGATIVO,
                "bajista": cls.NEGATIVO,
                "bearish": cls.NEGATIVO,
                "neutral": cls.NEUTRAL,
                "neutro": cls.NEUTRAL,
            }
            if val_clean in mapping:
                return mapping[val_clean]
        return None


class SentimentResult(BaseModel):
    """Resultado del análisis de sentimiento extraído de una o varias noticias financieras."""

    label: SentimentLabel = Field(
        ...,
        description="Sentimiento cualitativo asignado (positivo, negativo o neutral)."
    )
    score: float = Field(
        ...,
        ge=-1.0,
        le=1.0,
        description="Puntuación numérica continua de -1.0 (muy bajista/negativo) a +1.0 (muy alcista/positivo)."
    )
    confidence: float = Field(
        ...,
        ge=0.0,
        le=1.0,
        description="Grado de certidumbre del modelo en su análisis (de 0.0 a 1.0)."
    )
    reasoning: str = Field(
        ...,
        min_length=10,
        max_length=1500,
        description="Justificación técnica concisa del impacto bursátil basada en la noticia."
    )
    affected_tickers: list[str] = Field(
        default_factory=list,
        description="Lista de tickers bursátiles identificados en el análisis (ej. ['SAN.MC'])."
    )

    @field_validator("score", "confidence")
    @classmethod
    def round_floats(cls, v: float) -> float:
        """Redondeamos métricas a 2 decimales para homogeneidad."""
        return round(float(v), 2)

    @field_validator("affected_tickers", mode="before")
    @classmethod
    def normalize_tickers(cls, v: list[str] | None) -> list[str]:
        """Normalizamos tickers a mayúsculas, quitamos espacios y eliminamos duplicados."""
        if not v:
            return []
        cleaned = []
        for ticker in v:
            if isinstance(ticker, str):
                item = ticker.strip().upper()
                if item and item not in cleaned:
                    cleaned.append(item)
        return cleaned

    @field_validator("reasoning", mode="before")
    @classmethod
    def strip_reasoning(cls, v: str) -> str:
        """Limpia saltos de línea redundantes o espacios en los extremos."""
        if isinstance(v, str):
            return " ".join(v.split()).strip()
        return v

    model_config = ConfigDict(use_enum_values=True)


class ArticleSentimentAnalysis(BaseModel):
    """Análisis de sentimiento asociado a un artículo específico de la base de datos."""

    article_id: Optional[int] = Field(
        default=None,
        description="ID del artículo en SQLite si proviene de base de datos."
    )
    article_title: str = Field(
        ...,
        min_length=5,
        description="Titular del artículo evaluado."
    )
    article_url: Optional[str] = Field(
        default=None,
        description="URL canónica del artículo."
    )
    sentiment: SentimentResult = Field(
        ...,
        description="Resultado analítico generado por el LLM."
    )
    model_name: str = Field(
        ...,
        description="Nombre del modelo de lenguaje que generó el análisis (ej. 'llama-3.2-3b-instruct')."
    )
    analyzed_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="Fecha y hora UTC en la que se ejecutó la inferencia."
    )


class RAGQueryResponse(BaseModel):
    """Estructura de respuesta para consultas RAG sobre un ticker o temática."""

    query: str = Field(
        ...,
        description="Pregunta o comando solicitado por el usuario."
    )
    ticker: Optional[str] = Field(
        default=None,
        description="Símbolo bursátil consultado si aplica."
    )
    articles_used: int = Field(
        ...,
        ge=0,
        description="Número de noticias recuperadas de SQLite utilizadas como contexto."
    )
    summary: str = Field(
        ...,
        min_length=10,
        description="Resumen contextualizado del sentimiento y noticias del valor."
    )
    aggregate_sentiment: SentimentResult = Field(
        ...,
        description="Sentimiento medio o ponderado del conjunto de noticias analizadas."
    )
    model_name: str = Field(
        ...,
        description="Modelo utilizado para responder la consulta."
    )
    analyzed_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="Momento de la ejecución de la consulta."
    )
