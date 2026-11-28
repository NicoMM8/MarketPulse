# Revisión del Sprint 2

* **Periodo:** Semanas 3 y 4 (Noviembre 2026)
* **Objetivo del Sprint (Sprint Goal):** Desarrollar la extracción de noticias financieras desde Yahoo Finance e Investing.com, el pipeline de ejecución concurrente con control de duplicados y la suite de pruebas automáticas con mocks y fixtures.
* **Estado:** Completado

---

## 1. Trabajo Realizado e Issues Cerradas

Durante este segundo sprint se ha desarrollado la capa de extracción de datos y persistencia del sistema:

1. **Issue #8 — Extractor asíncrono base y scraper de Yahoo Finance:**
   - Creación de la clase base `BaseScraper` (`backend/app/services/scraper/base.py`) con cabeceras HTTP de navegador y cliente asíncrono `httpx`.
   - Implementación de `YahooFinanceScraper` (`backend/app/services/scraper/yahoo.py`) con soporte dual: lectura de feeds RSS XML mediante `lxml` y parseo del artículo completo en HTML con BeautifulSoup.
   - Mapeo y detección de símbolos bursátiles del IBEX-35 y principales valores internacionales.

2. **Issue #9 — Pruebas unitarias de Yahoo Finance con mocks y fixtures:**
   - Creación de archivos de muestra reales en español en `backend/tests/fixtures/` (`yahoo_rss_sample.xml` y `yahoo_html_sample.html`).
   - Batería de 6 pruebas unitarias con `AsyncMock` y `pytest-asyncio` (`backend/tests/test_yahoo_scraper.py`) validando titulares, limpieza de texto, fechas UTC y control de errores HTTP.

3. **Issue #10 — Extractor dinámico con Playwright para Investing.com:**
   - Implementación de `InvestingScraper` (`backend/app/services/scraper/investing.py`) usando Chromium headless.
   - Cierre automático del banner de cookies y políticas de privacidad.
   - Optimización de velocidad interceptando peticiones de red (`page.route`) para bloquear imágenes, fuentes y hojas de estilo no necesarias, evitando timeouts y reduciendo el consumo de memoria.
   - Fixture de prueba `investing_muestra.html` y 4 pruebas unitarias con mock de navegador (`backend/tests/test_investing_scraper.py`).

4. **Issue #11 — Pipeline de ingestión concurrente y script de terminal:**
   - Definición del modelo de métricas `IngestionStats` y la clase `NewsIngestionPipeline` (`backend/app/services/scraper/pipeline.py`).
   - Ejecución en paralelo mediante `asyncio.gather`, aislando fallos para que si una fuente cae la otra siga funcionando.
   - Script ejecutable `backend/run_scraper.py` con argumentos de consola (`--source`, `--limit`, `--init-db`) y tabla resumen de resultados.

5. **Issue #12 — Pruebas de integración del pipeline:**
   - Pruebas de integración sobre SQLite en memoria (`backend/tests/test_pipeline.py`) usando `MockScraper`.
   - Verificación de 4 casos clave: ejecución completa con varias fuentes, deduplicación e idempotencia en segunda ejecución, tolerancia ante caídas de red y ejecución filtrada por una sola fuente.

6. **Issue #13 — Documentación del Sprint 2 y actualización de guías:**
   - Redacción de la revisión del sprint con problemas encontrados y soluciones adoptadas.
   - Actualización del `README.md` con las instrucciones del CLI y el ajuste de la hoja de ruta de releases.

---

## 2. Métricas de Calidad y Pruebas

- **Total de pruebas automáticas:** 23 pruebas pasando al 100% (`23 passed in 1.99s`).
  - 5 pruebas unitarias de esquemas Pydantic (`test_schemas.py`).
  - 4 pruebas de integración del repositorio relacional (`test_repository.py`).
  - 6 pruebas unitarias de Yahoo Finance (`test_yahoo_scraper.py`).
  - 4 pruebas unitarias de Investing.com (`test_investing_scraper.py`).
  - 4 pruebas de integración del pipeline (`test_pipeline.py`).
- **Commits realizados:** Commits individuales por funcionalidad y por cada prueba de integración (`#8`, `#9`, `#10`, `#11`, `#12`).

---

## 3. Dificultades Encontradas y Soluciones Técnicas

* **Cambio en el endpoint RSS de Yahoo Finance:** El feed habitual `/news/rssindex` devolvía error 404 al consultar desde España. Se localizó y configuró el endpoint regionalizado activo `feeds.finance.yahoo.com/rss/2.0/headline?region=ES&lang=es-ES`.
* **Carga lenta y consumo de memoria en Investing.com:** Al tener muchos anuncios y scripts de seguimiento, Playwright tardaba demasiado en cargar cada noticia. La solución fue cancelar a nivel de red las peticiones de imágenes, fuentes y estilos pesados con `route.abort()`.
* **Inserción concurrente y control de duplicados en SQLite:** Al extraer de varias fuentes a la vez podíamos encontrarnos con la misma noticia repetida. La comprobación previa por `content_hash` en `ArticleRepository` evita duplicados y mantiene la base de datos limpia.

---

## 4. Planificación para el Sprint 3 y Primera Release

Siguiendo las recomendaciones del tutor, la **primera release funcional (`v0.1.0`)** se publicará al completar el **Sprint 3**, uniendo la extracción con el primer módulo analítico:

- Conectar con **LM Studio** en local (`http://localhost:1234/v1`) con un modelo ligero (Llama 3.2 o Mistral).
- Construir el flujo **RAG** en `backend/app/services/nlp/`: consultar noticias guardadas en SQLite y pasárselas al LLM local para clasificar el sentimiento (Positivo, Negativo, Neutral, Confianza %).
- Crear la etiqueta oficial **Release v0.1.0 (Ingestión + RAG)**.
