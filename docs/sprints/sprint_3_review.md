# Revisión del Sprint 3

* **Periodo:** 30 de Noviembre – 17 de Diciembre de 2026 (Semanas 5 y 6)
* **Objetivo del Sprint (Sprint Goal):** Integrar un Modelo de Lenguaje (LLM) en local mediante LM Studio y construir la arquitectura RAG sobre SQLite para extraer sentimiento financiero estructurado y cerrar la primera release funcional (`v0.1.0`).
* **Estado:** Completado

---

## 1. Trabajo Realizado e Issues Cerradas

Durante este tercer sprint se ha construido el núcleo de análisis de sentimiento y recuperación documental (RAG):

1. **Issue #14 — Esquemas Pydantic para análisis de sentimiento:**
   - Definición de `SentimentLabel`, `SentimentResult`, `ArticleSentimentAnalysis` y `RAGQueryResponse` en `backend/app/schemas/sentiment.py`.
   - Validación estricta de rangos (`score` entre `-1.0` y `+1.0`, `confidence` entre `0.0` y `1.0`), redondeo a dos decimales y normalización de sinónimos en inglés o jerga bursátil (`positive`, `bullish`, `alcista`).
   - 12 pruebas unitarias de validación en `backend/tests/test_sentiment_schemas.py`.

2. **Issue #15 — Cliente asíncrono para LM Studio (`localhost:1234/v1`):**
   - Incorporación de parámetros de conexión al servidor local (`LM_STUDIO_URL`, `LLM_MODEL_NAME`, `LLM_TIMEOUT`, `LLM_TEMPERATURE`) en `backend/app/core/config.py` y plantilla `backend/.env.example`.
   - Implementación de `LMStudioClient` en `backend/app/services/nlp/llm_client.py` sobre `httpx.AsyncClient` con comprobación de salud (`/models`), temperatura baja (`0.1`) y excepciones diferenciadas para servidor apagado (`LLMConnectionError`) o respuestas erróneas (`LLMResponseError`).

3. **Issue #16 — Prompts financieros y salida estructurada JSON Mode:**
   - Redacción del prompt de sistema en español, esquema estricto `SENTIMENT_JSON_SCHEMA` y 3 ejemplos guiados (*few-shot*) en `backend/app/services/nlp/prompts.py`.
   - Constructores `build_article_messages` y `build_rag_messages` con recorte de longitud por noticia para no saturar la ventana de contexto de modelos pequeños.
   - Parseador `parse_sentiment_response` capaz de limpiar bloques ` ```json ` o texto auxiliar antes de validar con Pydantic.

4. **Issue #17 — Recuperación en SQLite y servicio RAG:**
   - Ampliación de `ArticleRepository` (`backend/app/models/repository.py`) con filtros por rango de fechas (`date_from`, `date_to`), búsqueda por ticker sobre la columna JSON y `search_for_rag` con limpieza de palabras vacías y ordenación por relevancia/fecha.
   - Implementación de `FinancialRAGService` en `backend/app/services/nlp/rag_service.py` conectando la recuperación en SQLite con LM Studio, tanto para lotes de noticias recientes (`analyze_latest`) como para preguntas por activo o texto libre (`query_market_sentiment`).

5. **Issue #18 — Batería de pruebas con Mocks e integración SQLite:**
   - Creación de respuestas simuladas en `backend/tests/fixtures/llm_responses.py`.
   - 8 pruebas de prompts y parseo (`test_prompts.py`), 6 pruebas de transporte HTTP con `httpx.MockTransport` (`test_llm_client.py`) y 5 pruebas de integración RAG con SQLite en memoria (`test_rag_service.py`).

6. **Issue #19 — Script interactivo de consola (`backend/run_nlp.py`):**
   - Herramienta CLI con soporte de `--check` (diagnóstico de LM Studio), `--latest`, `--ticker`, `--query`, `--source` y salida formateada en consola.

7. **Issue #20 — Documentación técnica y primera Release oficial (`v0.1.0`):**
   - Cierre de la revisión del sprint, actualización del `README.md` y publicación de la etiqueta `v0.1.0` uniendo ingestión + SQLite + RAG local.

---

## 2. Métricas de Calidad y Pruebas

- **Total de pruebas automáticas:** **54 pruebas pasando al 100%** (`54 passed in 1.73s`).
  - `test_schemas.py`: 5 pruebas unitarias de artículos.
  - `test_repository.py`: 4 pruebas de persistencia e idempotencia.
  - `test_yahoo_scraper.py`: 6 pruebas unitarias de Yahoo Finance.
  - `test_investing_scraper.py`: 4 pruebas unitarias con mock de Playwright.
  - `test_pipeline.py`: 4 pruebas de integración del pipeline de ingestión.
  - `test_sentiment_schemas.py`: 12 pruebas de esquemas de sentimiento.
  - `test_prompts.py`: 8 pruebas de construcción de prompts y limpieza JSON.
  - `test_llm_client.py`: 6 pruebas unitarias del cliente LM Studio.
  - `test_rag_service.py`: 5 pruebas de integración del servicio RAG.
- **Estado de hitos:** Primera release funcional **v0.1.0** lista para entrega intermedia.

---

## 3. Decisiones Técnicas y Dificultades Resueltas

* **Inferencia local + RAG frente a entrenamiento propio:** Siguiendo las indicaciones recibidas en tutoría, se descartó cualquier reentrenamiento de pesos en favor de una arquitectura RAG sobre LM Studio con un modelo cuantizado de 3B parámetros (`Llama-3.2-3B-Instruct`), logrando ejecución local sin coste de APIs externas.
* **Control de formato en modelos pequeños:** Los modelos ligeros en local a veces envuelven la salida JSON en bloques markdown o añaden frases de cortesía. Combinar `SENTIMENT_JSON_SCHEMA`, ejemplos *few-shot* y la limpieza previa en `parse_sentiment_response` evita fallos de decodificación.
* **Evitar alucinaciones sin evidencia:** Si `search_for_rag` no encuentra noticias recientes en SQLite para la consulta solicitada, `FinancialRAGService` devuelve directamente una respuesta neutral con confianza `0.0` sin llegar a invocar al LLM.
* **Ejecución secuencial en análisis por lotes:** A diferencia del scraper web (que lanza peticiones en paralelo), `analyze_latest` procesa las noticias de una en una para no saturar la cola ni la VRAM de LM Studio en un equipo personal.

---

## 4. Planificación para el Sprint 4 (Release `v0.2.0`)

Con la extracción y el motor RAG operativos, el siguiente sprint expondrá el sistema como servicio web:

- Arranque de **FastAPI** (`backend/app/main.py`) con gestión de ciclo de vida y documentación OpenAPI automática.
- Endpoints REST en `backend/app/api/` para listar noticias, lanzar consultas RAG por ticker y obtener métricas agregadas de sentimiento.
- Ampliación del modelo relacional para persistir los análisis de sentimiento generados en SQLite evitando recalcular noticias ya evaluadas.
- Pruebas de endpoints con `TestClient` / `AsyncClient` y publicación de la **Release v0.2.0**.
