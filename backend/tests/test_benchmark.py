"""
Pruebas unitarias para el módulo de benchmark y evaluación del LLM local (Issue #27).
"""

import json
import httpx
import pytest

from app.schemas.sentiment import SentimentLabel
from app.services.nlp.benchmark import BenchmarkCase, GOLD_BENCHMARK_CASES, run_llm_benchmark
from app.services.nlp.llm_client import LMStudioClient
from tests.fixtures.llm_responses import (
    MALFORMED_TEXT_RESPONSE,
    VALID_NEGATIVE_JSON,
    VALID_POSITIVE_JSON,
    make_chat_completion_payload,
)


@pytest.mark.asyncio
async def test_benchmark_perfect_score_and_latency_metrics():
    """Verifica cálculo de validez JSON, accuracy y latencias cuando todas las salidas son válidas."""
    cases = [
        GOLD_BENCHMARK_CASES[0],  # positivo
        GOLD_BENCHMARK_CASES[3],  # negativo
    ]

    captured_formats = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        captured_formats.append(body.get("response_format"))
        payload = VALID_POSITIVE_JSON if len(captured_formats) == 1 else VALID_NEGATIVE_JSON
        return httpx.Response(200, json=make_chat_completion_payload(payload))

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as mock_http:
        client = LMStudioClient(http_client=mock_http)
        report = await run_llm_benchmark(llm_client=client, cases=cases, use_json_schema=True)

    assert report.total_cases == 2
    assert report.valid_json_count == 2
    assert report.json_validity_rate == 1.0
    assert report.correct_label_count == 2
    assert report.accuracy == 1.0
    assert report.avg_latency_ms >= 0.0
    assert report.p95_latency_ms >= report.min_latency_ms
    assert all(fmt is not None for fmt in captured_formats)


@pytest.mark.asyncio
async def test_benchmark_handles_malformed_json_and_no_schema_flag():
    """Verifica que salidas inválidas penalizan validez/accuracy sin abortar el benchmark."""
    cases = [
        BenchmarkCase(
            case_id="c1",
            title="Santander mejora margen",
            content="Los ingresos crecen con fuerza en todos los mercados principales.",
            tickers=["SAN.MC"],
            expected_label=SentimentLabel.POSITIVO,
        ),
        BenchmarkCase(
            case_id="c2",
            title="Repsol recorta previsiones",
            content="La caída del precio del crudo reduce el beneficio trimestral esperado.",
            tickers=["REP.MC"],
            expected_label=SentimentLabel.NEGATIVO,
        ),
    ]

    call_idx = 0
    captured_formats = []

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal call_idx
        call_idx += 1
        body = json.loads(request.content.decode("utf-8"))
        captured_formats.append(body.get("response_format"))
        raw = VALID_POSITIVE_JSON if call_idx == 1 else MALFORMED_TEXT_RESPONSE
        return httpx.Response(200, json=make_chat_completion_payload(raw))

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as mock_http:
        client = LMStudioClient(http_client=mock_http)
        report = await run_llm_benchmark(
            llm_client=client,
            cases=cases,
            use_json_schema=False,
            include_examples=False,
        )

    assert report.total_cases == 2
    assert report.valid_json_count == 1
    assert report.json_validity_rate == 0.5
    assert report.correct_label_count == 1
    assert report.accuracy == 0.5
    assert report.results[1].json_valid is False
    assert report.results[1].error is not None
    assert all(fmt is None for fmt in captured_formats)
