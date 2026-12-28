# Revisión del Sprint 4

* **Periodo:** 18 de Diciembre – 28 de Diciembre de 2026 (Semanas 7 y 8)
* **Objetivo del Sprint (Sprint Goal):** Exponer el núcleo de ingestión y análisis RAG como una API REST completa con FastAPI, persistir los resultados de sentimiento en SQLite, añadir métricas agregadas y construir un benchmark reproducible del LLM local para cerrar la Release `v0.2.0`.
* **Estado:** Completado

---

## 1. Trabajo Realizado e Issues Cerradas

Durante este cuarto sprint se ha transformado el motor de consola en un servicio web preparado para el futuro dashboard:

1. **Issue #22 — Persistencia y caché de análisis de sentimiento en SQLite:**
   - Creación del modelo relacional `ArticleSentiment` (`backend/app/models/sentiment.py`) vinculado a `Article` con restricción única `(article_id, model_name)`.
   - Implementación de `SentimentRepository` (`backend/app/models/sentiment_repository.py`) con guardado idempotente (`save_analysis`), listado filtrado (`list_analyses`), resumen agregado (`get_summary_metrics`) y agrupación diaria (`get_timeline_metrics`).
   - Integración de caché en `FinancialRAGService` (`backend/app/services/nlp/rag_service.py`) para reutilizar análisis previos sin re-invocar a LM Studio.
   - 3 pruebas en `backend/tests/test_sentiment_repository.py`.

2. **Issue #23 — Configuración base de FastAPI, CORS y endpoint de salud:**
   - Creación de `backend/app/main.py` con gestión de ciclo de vida (`lifespan` llamando a `init_db()`), middleware CORS para desarrollo local y enrutador `/api/v1` en `backend/app/api/__init__.py`.
   - Endpoint `GET /api/v1/health` en `backend/app/api/health.py` que verifica el estado de SQLite, conteos actuales y disponibilidad de LM Studio.

3. **Issue #24 — Endpoints REST de noticias financieras y ejecución del scraper:**
   - Endpoints `GET /api/v1/articles` (paginación y filtros por `source`, `ticker`, `date_from`, `date_to`), `GET /api/v1/articles/tickers` y `GET /api/v1/articles/{article_id}` en `backend/app/api/articles.py`.
   - Endpoint `POST /api/v1/scraper/run` en `backend/app/api/scraper.py` para ejecutar `NewsIngestionPipeline` bajo demanda (completo o por fuente).
   - 5 pruebas en `backend/tests/test_api_articles.py`.

4. **Issue #25 — Endpoints REST de análisis de sentimiento y consultas RAG:**
   - Endpoints en `backend/app/api/sentiment.py`: `GET /api/v1/sentiment/analyses`, `GET /api/v1/sentiment/metrics`, `GET /api/v1/sentiment/timeline`, `POST /api/v1/sentiment/analyze/{article_id}` (con soporte de `?force=true`) y `POST /api/v1/sentiment/analyze-latest`.
   - Endpoint `POST /api/v1/rag/query` en `backend/app/api/rag.py` con manejo explícito de errores `503` (LM Studio apagado) y `502` (respuesta malformada).
   - 3 pruebas en `backend/tests/test_api_sentiment_rag.py`.

5. **Issue #26 — Pruebas de integración E2E de la API REST:**
   - Suite de integración en `backend/tests/test_api_integration.py` sobre `httpx.ASGITransport` y SQLite en memoria cubriendo el flujo completo (`scraper -> articles -> sentiment -> metrics -> rag`) y casos borde (`?force=true`, `502`, `503`).

6. **Issue #27 — Script de benchmark y evaluación del LLM local:**
   - Motor de evaluación `run_llm_benchmark` y dataset dorado equilibrado (`GOLD_BENCHMARK_CASES`) en `backend/app/services/nlp/benchmark.py`.
   - Script CLI `backend/run_benchmark.py` con soporte de `--mock`, `--limit`, `--no-schema`, `--no-examples` y exportación JSON (`--output`).
   - 2 pruebas unitarias en `backend/tests/test_benchmark.py`.

7. **Issue #28 — Documentación del Sprint 4 y Release `v0.2.0`:**
   - Actualización de versión a `0.2.0` en `backend/app/core/config.py` y `backend/pyproject.toml`.
   - Revisión del Sprint 4, actualización del `README.md` y publicación de la etiqueta `v0.2.0`.

---

## 2. Métricas de Calidad y Pruebas

- **Total de pruebas automáticas:** **69 pruebas pasando al 100%** (`pytest` sobre `backend/tests/`):
  - `test_schemas.py`: 5 pruebas de validación de artículos.
  - `test_repository.py`: 4 pruebas de persistencia de artículos.
  - `test_yahoo_scraper.py`: 6 pruebas de Yahoo Finance.
  - `test_investing_scraper.py`: 4 pruebas de Investing.com.
  - `test_pipeline.py`: 4 pruebas del pipeline de ingestión.
  - `test_sentiment_schemas.py`: 12 pruebas de esquemas de sentimiento.
  - `test_prompts.py`: 8 pruebas de prompts y parseo JSON.
  - `test_llm_client.py`: 6 pruebas del cliente LM Studio.
  - `test_rag_service.py`: 5 pruebas del servicio RAG.
  - `test_sentiment_repository.py`: 3 pruebas de caché y métricas agregadas.
  - `test_api_articles.py`: 5 pruebas de `/health`, `/articles` y `/scraper/run`.
  - `test_api_sentiment_rag.py`: 3 pruebas de `/sentiment/*` y `/rag/query`.
  - `test_api_integration.py`: 2 pruebas E2E con casos borde.
  - `test_benchmark.py`: 2 pruebas del módulo de benchmark.
- **Estado de hitos:** Segunda release funcional **v0.2.0** completada.

---

## 3. Decisiones Técnicas y Dificultades Resueltas

* **Caché por par `(article_id, model_name)`:** Guardar la clave compuesta permite reevaluar noticias si se cambia de modelo en LM Studio o en `.env`, evitando recalcular inferencias repetidas para el mismo modelo.
* **Orden de rutas en FastAPI (`/articles/tickers` antes de `/articles/{article_id}`):** Se registró `/tickers` antes de la ruta parametrizada por entero para evitar colisiones de enrutamiento en Starlette.
* **Separación de errores `502` vs `503` en inferencia:** Si LM Studio no está levantado se devuelve `503 Service Unavailable`; si responde con texto no conforme al esquema esperado se devuelve `502 Bad Gateway`, facilitando mensajes claros en el futuro frontend.

---

## 4. Planificación para los Sprints 5 y 6 (Release `v1.0.0`)

Con la API REST y la persistencia operativa, los dos últimos sprints abordarán la interfaz de usuario y el despliegue:

- Desarrollo del dashboard interactivo en `frontend/` con **React + Vite + Tailwind CSS**.
- Gráficos de evolución temporal (`/sentiment/timeline`), tarjetas de distribución (`/sentiment/metrics`), buscador por ticker y panel de consultas RAG.
- Soporte de internacionalización (**ES / EN**) en toda la interfaz.
- Contenedorización completa con `Dockerfile` y `docker-compose.yml` y cierre de la memoria del TFG.
