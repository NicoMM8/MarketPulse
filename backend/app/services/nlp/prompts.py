"""
Plantillas de prompts y configuración de salida JSON estructurada para el LLM local (Issue #16).
Define el rol de analista financiero, los criterios de clasificación bursátil y ejemplos
guiados (few-shot) para minimizar alucinaciones en modelos cuantizados pequeños.
"""

import json
import re
from typing import Any, Optional, Sequence

from app.schemas.sentiment import SentimentResult

# Esquema JSON compatible con el modo estructurado de LM Studio (OpenAI response_format)
SENTIMENT_JSON_SCHEMA: dict[str, Any] = {
    "type": "json_schema",
    "json_schema": {
        "name": "financial_sentiment_result",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {
                "label": {
                    "type": "string",
                    "enum": ["positivo", "negativo", "neutral"],
                    "description": "Clasificación del impacto bursátil esperado.",
                },
                "score": {
                    "type": "number",
                    "minimum": -1.0,
                    "maximum": 1.0,
                    "description": "Puntuación continua de -1.0 (muy negativo) a +1.0 (muy positivo).",
                },
                "confidence": {
                    "type": "number",
                    "minimum": 0.0,
                    "maximum": 1.0,
                    "description": "Grado de certidumbre del análisis entre 0.0 y 1.0.",
                },
                "reasoning": {
                    "type": "string",
                    "description": "Justificación breve en español (1 o 2 frases) basada únicamente en el texto.",
                },
                "affected_tickers": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Lista de tickers bursátiles mencionados o afectados (ej. ['SAN.MC']).",
                },
            },
            "required": ["label", "score", "confidence", "reasoning", "affected_tickers"],
            "additionalProperties": False,
        },
    },
}

SENTIMENT_SYSTEM_PROMPT: str = """Eres un analista financiero cuantitativo especializado en renta variable europea (IBEX-35) y mercado estadounidense.
Tu tarea es evaluar el sentimiento e impacto bursátil de las noticias proporcionadas y devolver ÚNICAMENTE un objeto JSON válido.

Criterios de evaluación:
- "positivo" (score entre 0.15 y 1.0): aumento de beneficio o ingresos, mejora de previsiones (guidance), recompra de acciones, subida de dividendo, contratos relevantes o reducción de deuda.
- "negativo" (score entre -1.0 y -0.15): caída de beneficios, rebaja de previsiones (profit warning), sanciones regulatorias, ampliaciones de capital dilutivas, huelgas o despidos por problemas de negocio.
- "neutral" (score entre -0.15 y 0.15): nombramientos rutinarios, datos sin impacto claro en resultados, o noticias donde los factores positivos y negativos se compensan.

Reglas estrictas:
1. Basa tu análisis EXCLUSIVAMENTE en los hechos del texto recibido. No inventes cifras, fechas ni rumores externos.
2. Redacta "reasoning" en español, en 1 o 2 frases directas y técnicas.
3. Incluye en "affected_tickers" los símbolos bursátiles en mayúsculas si aparecen o se deducen con claridad (ej. SAN.MC, TEF.MC, BBVA.MC, IBE.MC, NVDA, AAPL). Si no hay ninguno claro, devuelve [].
4. Responde SOLO con el JSON, sin bloques markdown (```json) ni explicaciones adicionales."""

# Ejemplos few-shot para estabilizar la salida en modelos locales de 3B-8B parámetros
FEW_SHOT_EXAMPLES: list[dict[str, str]] = [
    {
        "user": (
            "Titular: Banco Santander eleva su beneficio anual un 14% y anuncia nueva recompra de acciones\n"
            "Contenido: La entidad ganó 12.574 millones de euros apoyada en el margen de intereses "
            "en España y Brasil, y destinará 1.500 millones adicionales a remunerar al accionista."
        ),
        "assistant": (
            '{"label": "positivo", "score": 0.82, "confidence": 0.94, '
            '"reasoning": "El crecimiento del 14% en beneficio neto junto con un programa de recompra de 1.500 millones refuerza la retribución al accionista.", '
            '"affected_tickers": ["SAN.MC"]}'
        ),
    },
    {
        "user": (
            "Titular: La CNMC abre expediente sancionador a varias constructoras por presunto pacto de precios\n"
            "Contenido: El regulador investiga posibles irregularidades en licitaciones públicas entre 2018 y 2023, "
            "lo que podría derivar en multas de hasta el 10% de su facturación."
        ),
        "assistant": (
            '{"label": "negativo", "score": -0.68, "confidence": 0.85, '
            '"reasoning": "La apertura de un expediente por el regulador introduce riesgo de multas significativas e incertidumbre jurídica para las compañías implicadas.", '
            '"affected_tickers": []}'
        ),
    },
    {
        "user": (
            "Titular: Inditex celebra este martes su junta ordinaria de accionistas sin cambios en el orden del día\n"
            "Contenido: El grupo textil someterá a votación las cuentas del ejercicio anterior ya auditadas "
            "y publicadas en marzo, sin anunciar nuevas inversiones ni cambios directivos."
        ),
        "assistant": (
            '{"label": "neutral", "score": 0.05, "confidence": 0.88, '
            '"reasoning": "La convocatoria corresponde a un trámite corporativo ordinario sobre cuentas ya conocidas por el mercado y no aporta catalizadores nuevos.", '
            '"affected_tickers": ["ITX.MC"]}'
        ),
    },
]


def _append_base_messages(include_examples: bool) -> list[dict[str, str]]:
    """Prepara la cabecera de mensajes con el prompt de sistema y los ejemplos few-shot."""
    messages: list[dict[str, str]] = [
        {"role": "system", "content": SENTIMENT_SYSTEM_PROMPT}
    ]
    if include_examples:
        for example in FEW_SHOT_EXAMPLES:
            messages.append({"role": "user", "content": example["user"]})
            messages.append({"role": "assistant", "content": example["assistant"]})
    return messages


def _extract_article_fields(article: Any) -> tuple[str, str, str, str]:
    """Extrae título, contenido, fuente y fecha tanto de modelos SQLAlchemy/Pydantic como de dicts."""
    if isinstance(article, dict):
        title = str(article.get("title", "")).strip()
        content = str(article.get("content", "")).strip()
        source = str(article.get("source", "desconocida")).strip()
        published_at = article.get("published_at", "")
    else:
        title = str(getattr(article, "title", "")).strip()
        content = str(getattr(article, "content", "")).strip()
        source = str(getattr(article, "source", "desconocida")).strip()
        published_at = getattr(article, "published_at", "")

    date_str = published_at.strftime("%Y-%m-%d") if hasattr(published_at, "strftime") else str(published_at)[:10]
    return title, content, source, date_str or "fecha no disponible"


def build_article_messages(
    title: str,
    content: str,
    tickers: Optional[list[str]] = None,
    max_content_chars: int = 2500,
    include_examples: bool = True,
) -> list[dict[str, str]]:
    """Construye la lista de mensajes para clasificar el sentimiento de una noticia individual."""
    messages = _append_base_messages(include_examples=include_examples)

    clean_content = " ".join(content.split()).strip()
    if len(clean_content) > max_content_chars:
        clean_content = clean_content[:max_content_chars].rstrip() + "..."

    lines = [f"Titular: {title.strip()}"]
    if tickers:
        lines.append(f"Tickers detectados previamente: {', '.join(tickers)}")
    lines.append(f"Contenido: {clean_content}")

    messages.append({"role": "user", "content": "\n".join(lines)})
    return messages


def build_rag_messages(
    query: str,
    articles: Sequence[Any],
    ticker: Optional[str] = None,
    max_chars_per_article: int = 800,
    include_examples: bool = True,
) -> list[dict[str, str]]:
    """
    Ensambla los mensajes para análisis RAG a partir de las noticias recuperadas de SQLite.
    Controla la longitud de cada noticia para respetar la ventana de contexto del modelo local.
    """
    if not articles:
        raise ValueError("Se necesita al menos una noticia de contexto para construir el prompt RAG.")

    messages = _append_base_messages(include_examples=include_examples)

    context_blocks: list[str] = []
    for idx, article in enumerate(articles, start=1):
        title, content, source, date_str = _extract_article_fields(article)
        clean_content = " ".join(content.split()).strip()
        if len(clean_content) > max_chars_per_article:
            clean_content = clean_content[:max_chars_per_article].rstrip() + "..."

        block = (
            f"[Noticia {idx}] Fuente: {source} | Fecha: {date_str}\n"
            f"Titular: {title}\n"
            f"Contenido: {clean_content}"
        )
        context_blocks.append(block)

    header = [f"Consulta del usuario: {query.strip()}"]
    if ticker:
        header.append(f"Activo principal consultado: {ticker.strip().upper()}")

    user_prompt = (
        "\n".join(header)
        + "\n\nContexto recuperado de la base de datos:\n"
        + "\n---\n".join(context_blocks)
        + "\n\nEvalúa el sentimiento agregado respondiendo a la consulta en base al contexto anterior "
        "y devuelve el objeto JSON solicitado."
    )

    messages.append({"role": "user", "content": user_prompt})
    return messages


def parse_sentiment_response(raw_response: str) -> SentimentResult:
    """
    Limpia la salida textual del modelo (bloques markdown o texto auxiliar) y valida
    el resultado contra el esquema Pydantic SentimentResult.
    """
    if not isinstance(raw_response, str) or not raw_response.strip():
        raise ValueError("La respuesta del modelo está vacía.")

    cleaned = raw_response.strip()

    # Eliminamos posibles bloques de código markdown ```json ... ```
    fence_match = re.search(r"```(?:json)?\s*(.*?)\s*```", cleaned, flags=re.DOTALL | re.IGNORECASE)
    if fence_match:
        cleaned = fence_match.group(1).strip()

    # Si el modelo añadió texto previo o posterior, aislamos el objeto JSON principal
    if not cleaned.startswith("{"):
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end != -1 and end > start:
            cleaned = cleaned[start : end + 1]

    try:
        payload = json.loads(cleaned)
    except json.JSONDecodeError as exc:
        raise ValueError(f"No se pudo decodificar el JSON del modelo: {exc}") from exc

    if not isinstance(payload, dict):
        raise ValueError("La respuesta JSON del modelo debe ser un objeto.")

    try:
        return SentimentResult(**payload)
    except Exception as exc:
        raise ValueError(f"El JSON del modelo no cumple el esquema SentimentResult: {exc}") from exc
