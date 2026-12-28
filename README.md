# MarketPulse
**Plataforma de Inteligencia Financiera y Análisis de Sentimiento basada en Extracción de Datos y Modelos de Lenguaje (LLMs)**

[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/)
[![CI Backend](https://github.com/NicoMM8/MarketPulse/actions/workflows/ci.yml/badge.svg)](https://github.com/NicoMM8/MarketPulse/actions/workflows/ci.yml)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688.svg)](https://fastapi.tiangolo.com/)
[![Playwright](https://img.shields.io/badge/Playwright-Web%20Scraping-45ba4b.svg)](https://playwright.dev/)
[![Docker](https://img.shields.io/badge/Docker-Ready-2496ED.svg)](https://www.docker.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

---

## Descripción del proyecto

**MarketPulse** es un Trabajo de Fin de Grado (TFG) para el **Grado en Ingeniería Informática (Modalidad Online)** de la **Universidad de Burgos (UBU)**.

El sistema implementa una arquitectura modular de tres capas diseñada para:
1. **Extracción y limpieza:** Extraer noticias financieras en tiempo real y diferido desde portales clave (*Yahoo Finance*, *Investing.com*) combinando feeds estructurados y web scraping dinámico mediante **Playwright**.
2. **Núcleo analítico con LLMs:** Procesar el contenido textual de cada noticia mediante Modelos de Lenguaje (LLMs) aplicando esquemas estructurados para clasificar el sentimiento (*Positivo*, *Negativo*, *Neutral*), grado de confianza porcentual y entidades financieras afectadas.
3. **Dashboard interactivo:** Presentar cuadros de mando, evolución temporal del sentimiento de mercado y análisis por activo financiero, incluyendo soporte de internacionalización (i18n).

---

## Arquitectura del sistema

```
marketpulse/
├── backend/                 # API REST (FastAPI), Scraping y Núcleo Analítico
│   ├── app/
│   │   ├── api/             # Endpoints y controladores REST
│   │   ├── core/            # Configuración, settings y base de datos
│   │   ├── models/          # Modelos relacionales (SQLAlchemy 2.0)
│   │   ├── schemas/         # Validación de esquemas y DTOs (Pydantic v2)
│   │   └── services/
│   │       ├── scraper/     # Extractores asíncronos (Yahoo Finance, Investing)
│   │       └── nlp/         # Pipeline LLM y análisis de sentimiento
│   ├── tests/               # Pruebas unitarias e integración con Pytest
│   └── pyproject.toml       # Dependencias y configuración de herramientas
├── frontend/                # Dashboard interactivo (React + Vite + Tailwind)
├── docs/                    # Documentación formal, sprints y manuales
└── docker-compose.yml       # Orquestación de contenedores
```

---

## Metodología y planificación de releases

En cumplimiento de las directrices de la EPS de la Universidad de Burgos para la modalidad online, el proyecto se gestiona mediante metodología Scrum dividida en 6 Sprints y 3 Releases funcionales e incrementales:

- **Release v0.1.0 (Sprints 1, 2 y 3):** Extracción de datos (Yahoo Finance e Investing con Playwright), persistencia SQLite con deduplicación por hash SHA-256 e integración del primer núcleo analítico RAG con LLM local (LM Studio).
- **Release v0.2.0 (Sprint 4):** Exposición de la API REST completa con FastAPI, endpoints de consulta estructurada, agregación temporal de sentimiento y benchmarks de evaluación.
- **Release v1.0.0 (Sprints 5 y 6):** Dashboard web interactivo (React + Vite + Tailwind), visualización de métricas de mercado, internacionalización (ES/EN), contenedorización con Docker Compose y despliegue final.

---

## Requisitos e instalación

### Requisitos previos
- Python >= 3.11
- Git
- [LM Studio](https://lmstudio.ai/) en local (con un modelo cargado, por defecto `llama-3.2-3b-instruct`, escuchando en `http://localhost:1234/v1`)
- Docker y Docker Compose (opcional para ejecución en contenedores)

### Configuración local del entorno de desarrollo (Backend)
```bash
# 1. Clonar el repositorio
git clone https://github.com/NicoMM8/MarketPulse.git
cd MarketPulse/backend

# 2. Crear y activar entorno virtual
python -m venv .venv
# En Windows:
.venv\Scripts\activate
# En Linux/macOS:
source .venv/bin/activate

# 3. Instalar dependencias
pip install -r requirements.txt

# 4. Instalar los navegadores de Playwright
playwright install chromium

# 5. Ejecutar la suite de pruebas
pytest -v

# 6. Ejecutar el pipeline de extracción e ingestión de noticias
python run_scraper.py --init-db

# Opcional: filtrar por fuente o limitar volumen
python run_scraper.py --source yahoo --limit 10
python run_scraper.py --source investing --limit 5

# 7. Configurar variables de entorno opcionales (copiar plantilla)
cp .env.example .env

# 8. Comprobar conexión con LM Studio y ejecutar análisis de sentimiento / RAG
python run_nlp.py --check
python run_nlp.py --latest 5
python run_nlp.py --ticker SAN.MC --limit 5
python run_nlp.py --query "¿Cómo evoluciona el sentimiento sobre Santander?"

# 9. Arrancar la API REST (FastAPI + Swagger en http://127.0.0.1:8000/docs)
uvicorn app.main:app --reload

# 10. Ejecutar el benchmark de evaluación del LLM local
python run_benchmark.py --mock
python run_benchmark.py --output benchmark_results.json
```

### Endpoints principales de la API REST (`/api/v1`)
- `GET /api/v1/health`: estado de SQLite, conteos y disponibilidad de LM Studio.
- `GET /api/v1/articles` y `GET /api/v1/articles/tickers`: listado paginado con filtros y tickers indexados.
- `POST /api/v1/scraper/run`: ejecución bajo demanda del pipeline de extracción.
- `POST /api/v1/sentiment/analyze/{article_id}` y `POST /api/v1/sentiment/analyze-latest`: análisis con caché en SQLite.
- `GET /api/v1/sentiment/analyses`, `/metrics` y `/timeline`: historial, distribución y evolución diaria.
- `POST /api/v1/rag/query`: consultas RAG sobre noticias almacenadas en SQLite.

---

## Seguimiento y auditoría del proyecto
- **Usuario UBU:** Se otorga acceso de lectura/auditoría al usuario del tribunal `ubutfgm` en GitHub.
- **Seguimiento Ágil:** La gestión de tareas se audita en la pestaña *Projects / Issues* del repositorio mediante *Milestones* por Sprint.

---

## Licencia
Distribuido bajo la Licencia MIT. Consulte `LICENSE` para más información.
