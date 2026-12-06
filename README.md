# ProyectaIA

**Sistema de proyección probabilística de rendimientos en instrumentos financieros mediante machine learning.**

Proyecto final de *Extracción de Conocimiento en Bases de Datos* · 9° cuatrimestre · Ing. en Desarrollo y Gestión de Software · UTBIS Puebla.

> Herramienta educativa. No constituye asesoría financiera.

## Qué hace
Una persona sin experiencia financiera elige **monto, plazo e instrumento** (S&P 500, Nasdaq, ETFs, acciones o CETES) y ProyectaIA le muestra **escenarios realistas** en lugar de una cifra prometida:

- **Pesimista (P10), central (P50) y optimista (P90)**, con la **probabilidad de perder dinero**.
- Comparación contra **CETES 28** y contra la **inflación de México**.
- Perfil de riesgo de cada instrumento (conservador, moderado, agresivo) con **K-Means**.
- Explicación en lenguaje sencillo generada por un **LLM (Gemini)**, en español o inglés.
- Para el jurado: métricas del modelo, validación walk-forward, SHAP y un backtest de estrategia cuantitativa.

## Documentación
| Documento | Contenido |
|---|---|
| [`docs/REPORTE_EJECUTIVO.md`](docs/REPORTE_EJECUTIVO.md) | Problema, solución, resultados y criterio SEAES |
| [`docs/MANUAL_TECNICO.md`](docs/MANUAL_TECNICO.md) | Arquitectura, datos, modelos, API, interfaz y operación |
| [`docs/DESPLIEGUE.md`](docs/DESPLIEGUE.md) | Despliegue paso a paso en AWS (S3 + EC2, Learner Lab) |
| `vault/` | Bóveda de Obsidian: bitácora, decisiones (ADR), experimentos y fases CRISP-DM |

## Arquitectura
```
Yahoo Finance · Banxico SIE · FRED
        │  ETL en Python (sin look-ahead)
        ▼
AWS S3 · Data Warehouse (raw/ · processed/ · models/)
        │  Entrenamiento: LightGBM cuantílico · K-Means · Monte Carlo
        ▼
┌──────────────────────── AWS EC2 · Docker Compose ────────────────────────┐
│  Streamlit :8501  ──HTTP──▶  FastAPI :8000  ◀──SQLAlchemy──▶  PostgreSQL │
│                                  │                                       │
│                                  └──▶ Gemini (explicación en lenguaje natural)
└───────────────────────────────────────────────────────────────────────────┘
```
Diagrama detallado: [`vault/06-Arquitectura/Arquitectura.md`](vault/06-Arquitectura/Arquitectura.md).

## Stack
Python 3.13 · uv · pandas · scikit-learn · LightGBM · Optuna · SHAP · FastAPI · Pydantic v2 · SQLAlchemy 2 · Alembic · PostgreSQL 16 · Streamlit · Plotly · google-genai · boto3 · Docker · AWS S3 y EC2.

## Requisitos
- Python 3.13 y [uv](https://docs.astral.sh/uv/)
- Docker Desktop
- AWS Academy Learner Lab (S3 + EC2)
- Token de Banxico SIE, API key de FRED y API key de Gemini (todos gratuitos)

## Inicio rápido (local)
```bash
cp .env.example .env                     # llenar los valores
uv sync                                  # dependencias
docker compose up -d db                  # base de datos (puerto 5433 en el host)

uv run python -m etl.pipeline            # 1. datos
uv run python -m ml.train                # 2. modelo de 12 meses
uv run python -m ml.train_corto          # 3. modelos de 1 y 3 meses
uv run alembic upgrade head              # 4. tablas
uv run uvicorn api.main:app --port 8000  # 5. API  → http://localhost:8000/docs
uv run streamlit run app/main.py         # 6. app  → http://localhost:8501
```
Todo con Docker: `docker compose up -d --build` → presentación en `http://localhost`, simulador en `:8501` y API en `:8000/docs`.

## Pruebas y calidad
```bash
uv run pytest
uv run ruff check . && uv run ruff format --check .
```

## Estructura
| Carpeta | Contenido |
|---|---|
| `core/` | Configuración (`.env`) y conexión a la BD |
| `etl/` | Extracción, limpieza, variables y carga a S3 |
| `ml/` | Entrenamiento, evaluación, Monte Carlo, K-Means y backtest |
| `api/` | FastAPI: routers, esquemas Pydantic, servicios y modelos SQLAlchemy |
| `migrations/` | Migraciones de Alembic |
| `app/` | Streamlit: páginas, componentes, tema e idiomas |
| `scripts/` | Sincronización con S3 y arranque de la API en Docker |
| `web/` | Página de presentación (landing) servida con nginx en el puerto 80 |
| `tests/` | Pruebas con pytest |
| `docs/` | Reporte ejecutivo, manual técnico, despliegue y capturas |
| `vault/` | Bóveda de Obsidian (memoria del proyecto) |

## Equipo
_(agregar integrantes y su rol)_
