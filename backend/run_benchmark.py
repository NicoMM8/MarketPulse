"""
Script CLI para ejecutar el benchmark de evaluación del LLM local (Issue #27).
Evalúa exactitud de sentimiento, validez de salida JSON y latencia por noticia.

Uso:
    python run_benchmark.py --mock
    python run_benchmark.py --limit 9 --output benchmark_results.json
    python run_benchmark.py --model llama-3.2-3b-instruct --no-schema
"""

import argparse
import asyncio
import json
import logging
from pathlib import Path
import sys

import httpx

sys.path.insert(0, str(Path(__file__).parent))

from app.core.config import settings
from app.services.nlp.benchmark import BenchmarkReport, GOLD_BENCHMARK_CASES, run_llm_benchmark
from app.services.nlp.llm_client import LLMClientError, LMStudioClient

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger("marketpulse.cli.benchmark")


def _build_mock_http_client() -> httpx.AsyncClient:
    """Construye un cliente HTTP simulado para validar el pipeline de benchmark sin LM Studio."""

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        prompt_text = body["messages"][-1]["content"].lower()

        if any(w in prompt_text for w in ("beneficio neto", "récord", "alza")):
            data = {
                "label": "positivo",
                "score": 0.78,
                "confidence": 0.90,
                "reasoning": "Catalizador positivo por mejora de resultados y retribución.",
                "affected_tickers": [],
            }
        elif any(w in prompt_text for w in ("recorta", "pierde", "morosidad")):
            data = {
                "label": "negativo",
                "score": -0.72,
                "confidence": 0.87,
                "reasoning": "Impacto negativo por deterioro de márgenes o provisiones.",
                "affected_tickers": [],
            }
        else:
            data = {
                "label": "neutral",
                "score": 0.0,
                "confidence": 0.82,
                "reasoning": "Comunicación corporativa ordinaria sin impacto financiero directo.",
                "affected_tickers": [],
            }

        payload = {
            "id": "mock-benchmark",
            "object": "chat.completion",
            "choices": [{"index": 0, "message": {"role": "assistant", "content": json.dumps(data)}}],
        }
        return httpx.Response(200, json=payload)

    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


def print_benchmark_report(report: BenchmarkReport) -> None:
    """Imprime en consola un resumen legible de las métricas del benchmark."""
    print("\n" + "=" * 72)
    print("           BENCHMARK DE EVALUACIÓN LLM — MARKETPULSE")
    print("=" * 72)
    print(f"  • Modelo evaluado:      {report.model_name}")
    print(f"  • JSON Schema estricto: {'Sí' if report.use_json_schema else 'No'}")
    print(f"  • Ejemplos few-shot:    {'Sí' if report.include_examples else 'No'}")
    print(f"  • Casos ejecutados:     {report.total_cases}")
    print("-" * 72)
    print(
        f"  • Validez JSON:         {report.valid_json_count}/{report.total_cases} "
        f"({report.json_validity_rate * 100:.1f}%)"
    )
    print(
        f"  • Exactitud (Accuracy): {report.correct_label_count}/{report.total_cases} "
        f"({report.accuracy * 100:.1f}%)"
    )
    print(
        f"  • Latencia (ms):        media={report.avg_latency_ms:.1f} | "
        f"min={report.min_latency_ms:.1f} | max={report.max_latency_ms:.1f} | p95={report.p95_latency_ms:.1f}"
    )
    if report.per_label_accuracy:
        breakdown = " | ".join(
            f"{lbl}={acc * 100:.0f}%" for lbl, acc in report.per_label_accuracy.items()
        )
        print(f"  • Desglose por clase:   {breakdown}")
    print("-" * 72)

    for item in report.results:
        status = "OK" if item.label_correct else ("BAD_JSON" if not item.json_valid else "MISS")
        pred = item.predicted_label or "error"
        print(
            f"  [{status:8}] {item.case_id:12} | esperado={item.expected_label:8} | "
            f"pred={pred:8} | {item.latency_ms:6.1f} ms"
        )
    print("=" * 72 + "\n")


def parse_args() -> argparse.Namespace:
    """Parsea argumentos CLI del script de benchmark."""
    parser = argparse.ArgumentParser(
        description="MarketPulse Benchmark — Evaluación de calidad y latencia del LLM local."
    )
    parser.add_argument("--url", type=str, default=settings.LM_STUDIO_URL, help="URL base de LM Studio.")
    parser.add_argument("--model", type=str, default=settings.LLM_MODEL_NAME, help="Modelo a evaluar.")
    parser.add_argument(
        "--limit",
        type=int,
        default=len(GOLD_BENCHMARK_CASES),
        help="Número máximo de casos del dataset dorado a ejecutar.",
    )
    parser.add_argument("--no-schema", action="store_true", help="Desactiva response_format JSON Schema.")
    parser.add_argument("--no-examples", action="store_true", help="Omite los ejemplos few-shot.")
    parser.add_argument("--output", type=str, default=None, help="Ruta de salida para guardar el informe JSON.")
    parser.add_argument(
        "--mock",
        action="store_true",
        help="Ejecuta el benchmark contra un transporte simulado sin requerir LM Studio activo.",
    )
    return parser.parse_args()


async def main() -> int:
    args = parse_args()
    cases = GOLD_BENCHMARK_CASES[: max(1, args.limit)]

    mock_http = _build_mock_http_client() if args.mock else None
    client = LMStudioClient(
        base_url=args.url,
        model_name="mock-financial-llm" if args.mock else args.model,
        http_client=mock_http,
    )

    try:
        if not args.mock and not await client.check_health():
            logger.error(
                "No se pudo conectar con LM Studio en %s. Usa --mock o inicia el servidor local.",
                args.url,
            )
            return 1

        report = await run_llm_benchmark(
            llm_client=client,
            cases=cases,
            use_json_schema=not args.no_schema,
            include_examples=not args.no_examples,
        )
        print_benchmark_report(report)

        if args.output:
            out_path = Path(args.output)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(report.model_dump_json(indent=2), encoding="utf-8")
            logger.info("Informe JSON guardado en %s", out_path)

        return 0
    except LLMClientError as exc:
        logger.error("Error durante la ejecución del benchmark: %s", exc)
        return 1
    finally:
        if mock_http is not None:
            await mock_http.aclose()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
