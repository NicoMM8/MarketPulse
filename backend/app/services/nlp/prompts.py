"""
Plantillas de prompts y configuración de salida JSON estructurada para el LLM local (Issue #16).
Define el rol de analista financiero, los criterios de clasificación bursátil y ejemplos
guiados (few-shot) para minimizar alucinaciones en modelos cuantizados pequeños.
"""

from typing import Any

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
