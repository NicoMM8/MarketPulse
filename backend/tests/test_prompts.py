"""
Pruebas unitarias para construcción de prompts y parseo de salidas JSON (Issue #18).
Verifica el montaje de mensajes individuales y RAG, control de longitud de contexto
y tolerancia frente a respuestas envueltas en markdown o mal formadas.
"""

from datetime import datetime, timezone
import pytest

from app.services.nlp.prompts import (
    FEW_SHOT_EXAMPLES,
    build_article_messages,
    build_rag_messages,
    parse_sentiment_response,
)
from tests.fixtures.llm_responses import (
    INVALID_RANGE_JSON,
    MALFORMED_TEXT_RESPONSE,
    MARKDOWN_WRAPPED_JSON,
    VALID_POSITIVE_JSON,
)


def test_build_article_messages_includes_few_shot_and_truncates():
    """Comprueba estructura de conversación, ejemplos few-shot y recorte de contenido largo."""
    long_content = "Beneficio récord en el trimestre. " * 20
    messages = build_article_messages(
        title="Santander bate estimaciones",
        content=long_content,
        tickers=["SAN.MC"],
        max_content_chars=80,
        include_examples=True,
    )

    expected_len = 1 + (len(FEW_SHOT_EXAMPLES) * 2) + 1
    assert len(messages) == expected_len
    assert messages[0]["role"] == "system"
    assert messages[-1]["role"] == "user"
    assert "Titular: Santander bate estimaciones" in messages[-1]["content"]
    assert "SAN.MC" in messages[-1]["content"]
    assert messages[-1]["content"].endswith("...")


def test_build_rag_messages_formats_multiple_articles():
    """Verifica el ensamblado numerado de noticias recuperadas para contexto RAG."""
    articles = [
        {
            "title": "Iberdrola firma acuerdo eólico",
            "content": "Nuevo parque marino de 500 MW en Europa.",
            "source": "yahoo_finance",
            "published_at": datetime(2026, 12, 10, 9, 30, tzinfo=timezone.utc),
        },
        {
            "title": "Regulador aprueba tarifas eléctricas",
            "content": "El marco regulatorio mantiene la retribución estable hasta 2030.",
            "source": "investing",
            "published_at": datetime(2026, 12, 11, 14, 0, tzinfo=timezone.utc),
        },
    ]

    messages = build_rag_messages(
        query="¿Cómo afectan las últimas noticias a Iberdrola?",
        articles=articles,
        ticker="ibe.mc",
        include_examples=False,
    )

    assert len(messages) == 2
    user_prompt = messages[1]["content"]
    assert "Activo principal consultado: IBE.MC" in user_prompt
    assert "[Noticia 1] Fuente: yahoo_finance | Fecha: 2026-12-10" in user_prompt
    assert "[Noticia 2] Fuente: investing | Fecha: 2026-12-11" in user_prompt


def test_build_rag_messages_empty_articles_raises():
    """No debe construir un prompt RAG si no hay artículos recuperados."""
    with pytest.raises(ValueError, match="al menos una noticia"):
        build_rag_messages(query="¿Cómo está BBVA?", articles=[])


def test_parse_sentiment_response_valid_and_markdown():
    """Acepta tanto JSON puro como JSON envuelto en bloques markdown con texto previo."""
    clean_res = parse_sentiment_response(VALID_POSITIVE_JSON)
    assert clean_res.label == "positivo"
    assert clean_res.score == 0.82
    assert clean_res.affected_tickers == ["SAN.MC"]

    wrapped_res = parse_sentiment_response(MARKDOWN_WRAPPED_JSON)
    assert wrapped_res.label == "positivo"
    assert wrapped_res.affected_tickers == ["IBE.MC"]


@pytest.mark.parametrize("bad_output", ["", "   ", MALFORMED_TEXT_RESPONSE, INVALID_RANGE_JSON])
def test_parse_sentiment_response_rejects_invalid_outputs(bad_output: str):
    """Lanza ValueError ante salidas vacías, texto sin JSON o métricas fuera de rango."""
    with pytest.raises(ValueError):
        parse_sentiment_response(bad_output)
