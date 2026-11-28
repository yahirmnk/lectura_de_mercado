# ProyectaIA

**Sistema de proyección probabilística de rendimientos en instrumentos financieros mediante machine learning.**

Proyecto final de *Extracción de Conocimiento en Bases de Datos*, UTBIS Puebla.

> Herramienta educativa. No constituye asesoría financiera.

## Qué hace
El usuario elige monto, plazo e instrumento (S&P 500, Nasdaq, ETFs, CETES) y el sistema proyecta escenarios realistas de rendimiento (P10 / P50 / P90 y probabilidad de pérdida) con un modelo LightGBM de regresión cuantílica, simulación Monte Carlo y segmentación K-Means. Un asistente con LLM explica el resultado en lenguaje claro.

## Arquitectura
Ver `vault/06-Arquitectura/Arquitectura.md`.

```
Yahoo Finance / Banxico / FRED → ETL (Python) → AWS S3 (Data Warehouse)
                                                    ↓
                                     Entrenamiento (LightGBM + K-Means)
                                                    ↓
              Streamlit (:8501) → FastAPI (:8000) ↔ PostgreSQL     [AWS EC2 · Docker]
```

## Requisitos
- Python 3.12 y [uv](https://docs.astral.sh/uv/)
- Docker Desktop
- Cuenta AWS Academy Learner Lab (S3 + EC2)
- Token de Banxico SIE, API key de FRED, API key de Anthropic

## Inicio rápido
```bash
cp .env.example .env          # llenar valores
uv sync                       # dependencias
uv run pre-commit install     # revisión automática de código
docker compose up -d db       # base de datos

uv run python -m etl.pipeline           # 1. datos → S3
uv run python -m ml.train               # 2. entrenar modelo
uv run uvicorn api.main:app --reload    # 3. API → http://localhost:8000/docs
uv run streamlit run app/main.py        # 4. interfaz → http://localhost:8501
```

Todo junto: `docker compose up -d --build`

## Estructura
| Carpeta | Contenido |
|---|---|
| `core/` | Configuración y clientes compartidos (S3, BD) |
| `etl/` | Extracción, limpieza, ingeniería de variables, carga |
| `ml/` | Entrenamiento, evaluación, serialización |
| `api/` | FastAPI, esquemas Pydantic, modelos SQLAlchemy |
| `app/` | Streamlit (tema en `app/styles/theme.css`) |
| `tests/` | Pruebas con pytest |
| `vault/` | Bóveda de Obsidian: bitácora, decisiones, CRISP-DM |
| `.claude/` | Agentes, skills y hooks de Claude Code |

## Despliegue
Ver `.claude/skills/deploy-ec2/SKILL.md` y `vault/06-Arquitectura/Despliegue.md`.

## Equipo
_(agregar integrantes)_
