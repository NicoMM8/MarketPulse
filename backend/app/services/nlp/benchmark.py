"""
Módulo de evaluación y benchmark para el núcleo NLP local (Issue #27).
Mide tasa de validez JSON, exactitud de clasificación de sentimiento y latencia
de inferencia sobre un conjunto de referencia de noticias financieras en español.
"""

from datetime import datetime, timezone
import logging
import math
import time
from typing import Optional

from pydantic import BaseModel, Field

from app.schemas.sentiment import SentimentLabel
from app.services.nlp.llm_client import LLMConnectionError, LLMResponseError, LMStudioClient
from app.services.nlp.prompts import (
    SENTIMENT_JSON_SCHEMA,
    build_article_messages,
    parse_sentiment_response,
)

logger = logging.getLogger("marketpulse.benchmark")


class BenchmarkCase(BaseModel):
    """Caso de prueba etiquetado para evaluar el rendimiento del LLM financiero."""

    case_id: str
    title: str
    content: str
    tickers: list[str] = Field(default_factory=list)
    expected_label: SentimentLabel


class BenchmarkItemResult(BaseModel):
    """Resultado individual de un caso ejecutado durante el benchmark."""

    case_id: str
    expected_label: str
    predicted_label: Optional[str] = None
    predicted_score: Optional[float] = None
    confidence: Optional[float] = None
    json_valid: bool
    label_correct: bool
    latency_ms: float
    error: Optional[str] = None


class BenchmarkReport(BaseModel):
    """Informe agregado de métricas del benchmark de inferencia local."""

    model_name: str
    use_json_schema: bool
    include_examples: bool
    executed_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    total_cases: int
    valid_json_count: int
    json_validity_rate: float
    correct_label_count: int
    accuracy: float
    avg_latency_ms: float
    min_latency_ms: float
    max_latency_ms: float
    p95_latency_ms: float
    per_label_accuracy: dict[str, float]
    results: list[BenchmarkItemResult]


GOLD_BENCHMARK_CASES: list[BenchmarkCase] = [
    BenchmarkCase(
        case_id="pos_san_01",
        title="Banco Santander eleva su beneficio neto un 14% y anuncia nueva recompra",
        content=(
            "La entidad supera las previsiones del consenso gracias al crecimiento del margen "
            "de intereses en Europa y América y confirma un programa de recompra de 1.500 millones."
        ),
        tickers=["SAN.MC"],
        expected_label=SentimentLabel.POSITIVO,
    ),
    BenchmarkCase(
        case_id="pos_itx_02",
        title="Inditex marca récord de ventas y mejora su margen bruto al 58%",
        content=(
            "El grupo textil registra un fuerte arranque de campaña en tienda física y canal online, "
            "elevando la generación de caja y la propuesta de dividendo anual."
        ),
        tickers=["ITX.MC"],
        expected_label=SentimentLabel.POSITIVO,
    ),
    BenchmarkCase(
        case_id="pos_ibe_03",
        title="Iberdrola revisa al alza su guía anual tras cerrar contratos renovables en EE. UU.",
        content=(
            "La energética mejora su previsión de EBITDA para el cierre del ejercicio apoyada "
            "en redes reguladas y acuerdos de compraventa de energía a largo plazo."
        ),
        tickers=["IBE.MC"],
        expected_label=SentimentLabel.POSITIVO,
    ),
    BenchmarkCase(
        case_id="neg_rep_04",
        title="Repsol recorta un 22% su beneficio por la caída del crudo y menores márgenes",
        content=(
            "El descenso del precio del barril Brent y la debilidad en el negocio de refino "
            "presionan los resultados trimestrales por debajo de lo esperado por los analistas."
        ),
        tickers=["REP.MC"],
        expected_label=SentimentLabel.NEGATIVO,
    ),
    BenchmarkCase(
        case_id="neg_tef_05",
        title="Telefónica pierde 180.000 clientes de fibra y reduce previsión de flujo de caja",
        content=(
            "La intensa competencia en tarifas de bajo coste obliga a la operadora a rebajar "
            "su estimación de caja libre y aumenta la preocupación sobre su nivel de deuda."
        ),
        tickers=["TEF.MC"],
        expected_label=SentimentLabel.NEGATIVO,
    ),
    BenchmarkCase(
        case_id="neg_bbva_06",
        title="BBVA sufre provisiones extraordinarias por morosidad y cae un 4,5% en bolsa",
        content=(
            "El incremento del coste del riesgo en carteras de consumo lastra la rentabilidad "
            "trimestral de la entidad y provoca recortes de precio objetivo por varias casas de análisis."
        ),
        tickers=["BBVA.MC"],
        expected_label=SentimentLabel.NEGATIVO,
    ),
    BenchmarkCase(
        case_id="neu_fer_07",
        title="Ferrovial convoca su junta ordinaria de accionistas para el próximo mes de abril",
        content=(
            "El consejo de administración ha aprobado el orden del día habitual que incluye "
            "la aprobación de cuentas anuales y la renovación estatutaria de auditores externos."
        ),
        tickers=["FER.MC"],
        expected_label=SentimentLabel.NEUTRAL,
    ),
    BenchmarkCase(
        case_id="neu_ams_08",
        title="Amadeus participa en una feria internacional de tecnología turística en Madrid",
        content=(
            "Directivos de la compañía presentarán ponencias técnicas sobre estándares de reservas "
            "aéreas sin cambios en sus objetivos financieros ni anuncios corporativos."
        ),
        tickers=["AMS.MC"],
        expected_label=SentimentLabel.NEUTRAL,
    ),
    BenchmarkCase(
        case_id="neu_acs_09",
        title="ACS publica el calendario oficial de pagos y resultados del próximo trimestre",
        content=(
            "La constructora ha remitido a la CNMV las fechas previstas de presentación de "
            "información financiera periódica sin incorporar variaciones en su cartera de proyectos."
        ),
        tickers=["ACS.MC"],
        expected_label=SentimentLabel.NEUTRAL,
    ),
]


def _percentile(values: list[float], pct: float) -> float:
    """Calcula un percentil lineal sobre una lista no vacía."""
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = (len(ordered) - 1) * pct
    lower = math.floor(idx)
    upper = math.ceil(idx)
    if lower == upper:
        return round(ordered[int(idx)], 2)
    weight = idx - lower
    return round(ordered[lower] * (1.0 - weight) + ordered[upper] * weight, 2)


async def run_llm_benchmark(
    llm_client: LMStudioClient,
    cases: Optional[list[BenchmarkCase]] = None,
    use_json_schema: bool = True,
    include_examples: bool = True,
) -> BenchmarkReport:
    """
    Ejecuta secuencialmente los casos de evaluación contra `llm_client`
    y devuelve un `BenchmarkReport` con métricas de calidad y latencia.
    """
    dataset = list(cases if cases is not None else GOLD_BENCHMARK_CASES)
    response_format = SENTIMENT_JSON_SCHEMA if use_json_schema else None

    results: list[BenchmarkItemResult] = []
    latencies: list[float] = []

    for case in dataset:
        messages = build_article_messages(
            title=case.title,
            content=case.content,
            tickers=case.tickers,
            include_examples=include_examples,
        )

        expected_val = (
            case.expected_label.value
            if isinstance(case.expected_label, SentimentLabel)
            else str(case.expected_label)
        )

        start = time.perf_counter()
        try:
            raw = await llm_client.chat_completion(
                messages=messages,
                response_format=response_format,
            )
            elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
            latencies.append(elapsed_ms)

            parsed = parse_sentiment_response(raw)
            predicted_val = str(parsed.label).lower()
            is_correct = predicted_val == expected_val

            results.append(
                BenchmarkItemResult(
                    case_id=case.case_id,
                    expected_label=expected_val,
                    predicted_label=predicted_val,
                    predicted_score=parsed.score,
                    confidence=parsed.confidence,
                    json_valid=True,
                    label_correct=is_correct,
                    latency_ms=elapsed_ms,
                )
            )
        except LLMConnectionError:
            raise
        except (LLMResponseError, ValueError) as exc:
            elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
            latencies.append(elapsed_ms)
            logger.warning("Fallo en caso %s: %s", case.case_id, exc)
            results.append(
                BenchmarkItemResult(
                    case_id=case.case_id,
                    expected_label=expected_val,
                    json_valid=False,
                    label_correct=False,
                    latency_ms=elapsed_ms,
                    error=str(exc),
                )
            )

    total = len(results)
    valid_count = sum(1 for r in results if r.json_valid)
    correct_count = sum(1 for r in results if r.label_correct)

    per_label_accuracy: dict[str, float] = {}
    for label in (SentimentLabel.POSITIVO.value, SentimentLabel.NEGATIVO.value, SentimentLabel.NEUTRAL.value):
        subset = [r for r in results if r.expected_label == label]
        if subset:
            per_label_accuracy[label] = round(
                sum(1 for r in subset if r.label_correct) / len(subset),
                4,
            )

    return BenchmarkReport(
        model_name=llm_client.model_name,
        use_json_schema=use_json_schema,
        include_examples=include_examples,
        total_cases=total,
        valid_json_count=valid_count,
        json_validity_rate=round(valid_count / total, 4) if total else 0.0,
        correct_label_count=correct_count,
        accuracy=round(correct_count / total, 4) if total else 0.0,
        avg_latency_ms=round(sum(latencies) / total, 2) if latencies else 0.0,
        min_latency_ms=round(min(latencies), 2) if latencies else 0.0,
        max_latency_ms=round(max(latencies), 2) if latencies else 0.0,
        p95_latency_ms=_percentile(latencies, 0.95),
        per_label_accuracy=per_label_accuracy,
        results=results,
    )
