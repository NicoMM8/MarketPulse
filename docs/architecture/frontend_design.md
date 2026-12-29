# Diseño del Frontend (MarketPulse)

En este documento se resume cómo se va a organizar la interfaz web en `frontend/`, qué pantallas tendrá, los componentes principales y qué endpoints de la API (`/api/v1`) va a usar cada parte.

## 1. Tecnologías elegidas

- **React + TypeScript + Vite:** para montar la aplicación web de forma rápida y tener tipado en las respuestas de la API.
- **Tailwind CSS:** para maquetar las pantallas sin tener que mantener ficheros CSS grandes.
- **Recharts + Lucide:** para las gráficas de evolución de sentimiento y los iconos de la interfaz.
- **Proxy de Vite:** en desarrollo, las llamadas a `/api` se redirigen al backend en `http://localhost:8000` para evitar problemas de CORS.

## 2. Pantallas y navegación

La aplicación tendrá un menú lateral fijo (y colapsable en pantallas pequeñas) para moverse entre cuatro vistas principales, además de una barra superior con el selector de ticker y el estado del servidor:

1. **Resumen (`Dashboard`):**
   - Tarjetas arriba con los datos principales: total de noticias analizadas, puntuación media (`score`), confianza media y cuántas noticias son positivas, negativas o neutras.
   - Una gráfica de línea con la evolución diaria del sentimiento (`GET /api/v1/sentiment/timeline`).
   - Una gráfica con el reparto por tipo de sentimiento (`GET /api/v1/sentiment/metrics`).

2. **Noticias (`News`):**
   - Listado paginado de noticias (`GET /api/v1/articles`) con filtros por fuente (`yahoo_finance` o `investing`), ticker y fechas.
   - Botón para lanzar el scraper desde la web (`POST /api/v1/scraper/run`) y traer noticias nuevas.
   - Botón para analizar las últimas noticias en lote (`POST /api/v1/sentiment/analyze-latest`) o analizar una noticia suelta (`POST /api/v1/sentiment/analyze/{id}`).
   - Al pinchar en una noticia se abre un modal con el texto completo (`GET /api/v1/articles/{id}`) y la opción de volver a analizarla ignorando la caché (`?force=true`).

3. **Consulta RAG (`RAG Query`):**
   - Caja de texto para preguntar en lenguaje natural (con ticker opcional y límite de noticias a usar) llamando a `POST /api/v1/rag/query`.
   - Muestra el sentimiento general que devuelve el modelo, el porcentaje de confianza, cuántas noticias de SQLite se han usado y la explicación.

4. **Historial (`Analyses`):**
   - Tabla con todos los análisis ya guardados en SQLite (`GET /api/v1/sentiment/analyses`), filtrable por etiqueta (`positivo`, `negativo`, `neutral`), ticker y fechas.
   - Botón para descargar los resultados filtrados en CSV o JSON.

## 3. Estructura de componentes

```text
App
├── AppLayout
│   ├── SidebarNav (Resumen, Noticias, Consulta RAG, Historial)
│   └── TopBar
│       ├── TickerSelector (GET /articles/tickers)
│       └── SystemHealthBadge (GET /health)
├── Views
│   ├── DashboardView (KpiCards, SentimentTimelineChart, DistributionChart)
│   ├── NewsExplorerView (FiltersBar, ScrapeButton, ArticlesTable, ArticleDetailModal)
│   ├── RagAssistantView (RagQueryForm, RagResultCard)
│   └── AnalysesHistoryView (AnalysesFilter, AnalysesTable, ExportButtons)
└── Shared
    ├── SentimentBadge (positivo / negativo / neutral)
    ├── LoadingSkeleton
    ├── EmptyState
    └── ErrorBanner (aviso si LM Studio está apagado - 503 o falla el JSON - 502)
```

## 4. Relación con los endpoints de la API (`/api/v1`)

| Pantalla / Componente | Endpoint | Para qué se usa |
| :--- | :--- | :--- |
| `SystemHealthBadge` | `GET /api/v1/health` | Ver si SQLite y LM Studio están activos |
| `TickerSelector` | `GET /api/v1/articles/tickers` | Rellenar el desplegable de tickers disponibles |
| `DashboardView` | `GET /api/v1/sentiment/metrics` | Sacar los totales y medias de sentimiento |
| `DashboardView` | `GET /api/v1/sentiment/timeline` | Pintar la gráfica de evolución por días |
| `NewsExplorerView` | `GET /api/v1/articles` | Cargar las noticias con paginación y filtros |
| `NewsExplorerView` | `POST /api/v1/scraper/run` | Ejecutar el scraper al pulsar el botón |
| `ArticleDetailModal` | `GET /api/v1/articles/{id}` | Mostrar el contenido completo de la noticia |
| `ArticleDetailModal` | `POST /api/v1/sentiment/analyze/{id}` | Analizar o recalcular (`?force=true`) una noticia |
| `NewsExplorerView` | `POST /api/v1/sentiment/analyze-latest` | Analizar varias noticias recientes seguidas |
| `RagAssistantView` | `POST /api/v1/rag/query` | Enviar una pregunta RAG sobre las noticias |
| `AnalysesHistoryView` | `GET /api/v1/sentiment/analyses` | Consultar el historial de análisis guardados |
