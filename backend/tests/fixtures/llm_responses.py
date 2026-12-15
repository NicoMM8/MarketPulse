"""
Respuestas simuladas de la API compatible con OpenAI de LM Studio (Issue #18).
Permiten probar el cliente HTTP, los parseadores JSON y el servicio RAG sin requerir
un servidor de inferencia local levantado durante la ejecución de pytest.
"""

from typing import Any


VALID_POSITIVE_JSON = (
    '{"label": "positivo", "score": 0.82, "confidence": 0.93, '
    '"reasoning": "El crecimiento del beneficio y la recompra de acciones mejoran la retribución al accionista.", '
    '"affected_tickers": ["SAN.MC"]}'
)

VALID_NEGATIVE_JSON = (
    '{"label": "negativo", "score": -0.71, "confidence": 0.86, '
    '"reasoning": "La revisión a la baja de previsiones y el aumento de deuda presionan los márgenes.", '
    '"affected_tickers": ["TEF.MC"]}'
)

MARKDOWN_WRAPPED_JSON = (
    "Aquí tienes el análisis solicitado:\n"
    "```json\n"
    '{"label": "bullish", "score": 0.65, "confidence": 0.88, '
    '"reasoning": "El nuevo contrato internacional impulsa la cartera de pedidos.", '
    '"affected_tickers": ["  ibe.mc ", "IBE.MC"]}\n'
    "```\n"
    "Espero que te sirva."
)

MALFORMED_TEXT_RESPONSE = (
    "Lo siento, como modelo de lenguaje no puedo ofrecer recomendaciones de inversión "
    "sin disponer de los estados financieros completos."
)

INVALID_RANGE_JSON = (
    '{"label": "positivo", "score": 2.4, "confidence": 0.9, '
    '"reasoning": "Valor de puntuación fuera del rango permitido [-1, 1].", '
    '"affected_tickers": ["BBVA.MC"]}'
)

MODELS_LIST_PAYLOAD: dict[str, Any] = {
    "object": "list",
    "data": [
        {"id": "llama-3.2-3b-instruct", "object": "model", "owned_by": "organization_owner"},
        {"id": "mistral-7b-instruct-v0.3", "object": "model", "owned_by": "organization_owner"},
    ],
}

EMPTY_CHOICES_PAYLOAD: dict[str, Any] = {
    "id": "chatcmpl-empty",
    "object": "chat.completion",
    "choices": [],
}


def make_chat_completion_payload(
    content: str,
    model: str = "llama-3.2-3b-instruct",
) -> dict[str, Any]:
    """Construye un payload JSON idéntico al devuelto por POST /v1/chat/completions."""
    return {
        "id": "chatcmpl-test-001",
        "object": "chat.completion",
        "model": model,
        "choices": [
            {
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": content,
                },
                "finish_reason": "stop",
            }
        ],
    }
