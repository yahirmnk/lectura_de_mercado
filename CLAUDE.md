# ProyectaIA — Instrucciones para Claude Code

## Qué es este proyecto
**ProyectaIA: Sistema de proyección probabilística de rendimientos en instrumentos financieros mediante machine learning.**
Proyecto final de *Extracción de Conocimiento en Bases de Datos* (9° cuatrimestre, Ing. en Desarrollo y Gestión de Software, UTBIS Puebla).

- El usuario elige monto, plazo e instrumento (S&P 500, Nasdaq, ETFs, CETES / instrumentos bancarios).
- El sistema proyecta **escenarios** de rendimiento (P10 / P50 / P90 y probabilidad de pérdida), no una cifra exacta.
- Ámbito: Estatal (Puebla). Criterio SEAES rector: **Innovación social** (apoyo: Vanguardia).
- Tecnología emergente: LLM (Gemini) que explica los resultados en lenguaje natural.
- **Exposición: miércoles 2 de diciembre de 2026.** Priorizar que todo funcione de punta a punta antes de pulir.

## Memoria del proyecto (Obsidian)
La bóveda está en `vault/`. Es la memoria entre sesiones.
- **Al iniciar una sesión:** lee `vault/00-Contexto/Proyecto.md`, `vault/00-Contexto/Plan.md`, `vault/00-Contexto/Rubrica.md` y la nota más reciente de `vault/01-Bitacora/`.
- **Al terminar una tarea relevante:** usa el skill `registrar-sesion`.
- **Decisión técnica nueva:** nota en `vault/02-Decisiones/` con formato ADR (ver ADRs existentes).
- **Modelo entrenado:** usa el skill `registrar-experimento`.
- **Avance de una fase CRISP-DM:** actualiza su nota en `vault/03-CRISP-DM/` (sirve para el reporte final).
- Enlaza notas con `[[wikilinks]]`. Escribe en español.

## Stack (no cambiar sin un ADR)
| Capa | Tecnología |
|---|---|
| Lenguaje | Python 3.13, gestor `uv` (ver ADR-006) |
| Datos | `yfinance`, API SIE de Banxico (`requests`), `fredapi` |
| Procesamiento | `pandas`, `numpy`, `pyarrow` (parquet) |
| ML | `scikit-learn`, `lightgbm` (regresión cuantílica), `optuna`, `shap`, `joblib` |
| Data Warehouse | AWS S3 vía `boto3` (`raw/`, `processed/`, `models/`) |
| BD | PostgreSQL 16 + pgvector, `SQLAlchemy 2`, `alembic`, `psycopg` |
| Backend | `FastAPI` + `uvicorn` + `pydantic v2` + `pydantic-settings` |
| Frontend | `Streamlit` + `plotly` (OBLIGATORIO por rúbrica) |
| LLM | Gemini vía SDK `google-genai` (ver ADR-004) |
| Calidad | `pytest`, `ruff`, `pre-commit` |
| Despliegue | Docker Compose en AWS EC2 (Ubuntu) |

## Estructura
```
core/     configuración (.env), clientes S3 y BD compartidos
etl/      extracción, limpieza, ingeniería de variables, carga a S3
ml/       entrenamiento, evaluación, serialización (.joblib)
api/      FastAPI: routers, schemas Pydantic, modelos SQLAlchemy
app/      Streamlit: main.py, paginas/, components/, styles/theme.css
tests/    pytest
vault/    bóveda Obsidian (memoria)
```

## Comandos
```bash
uv sync                                         # instalar dependencias
uv run python -m etl.pipeline                   # correr ETL
uv run python -m ml.train                       # entrenar modelo
uv run uvicorn api.main:app --reload --port 8000
uv run streamlit run app/main.py
uv run pytest
uv run ruff check . --fix && uv run ruff format .
docker compose up -d --build                    # todo el sistema
```

## Reglas
- Configuración **solo** vía `core/config.py` (pydantic-settings) leyendo `.env`. Nunca hardcodear credenciales. Nunca leer, imprimir ni commitear `.env`.
- **Series de tiempo:** nunca mezclar futuro con pasado. Validación con `TimeSeriesSplit` / walk-forward, sin `shuffle`. Cuidado con *look-ahead bias* al crear variables (usar solo información disponible en la fecha t).
- El modelo predice **distribuciones** (P10, P50, P90). Siempre comparar contra un baseline (promedio histórico).
- Métricas que pide la rúbrica: RMSE y R² (supervisado); Codo, Silueta y Davies-Bouldin (K-Means). Extra: pinball loss y cobertura de intervalos.
- La interfaz muestra siempre el aviso: "Herramienta educativa. No constituye asesoría financiera."
- Datos personales mínimos (sin nombre real ni CURP). Cumplir LFPDPPP.
- Estética de la interfaz: terminal de trading oscura (ver `app/styles/theme.css`). Inspiración en plataformas de trading, **sin logos, nombres ni marcas de terceros**.
- Funciones con type hints y docstrings breves en español.
- Antes de dar una tarea por terminada: `pytest` en verde y `ruff` limpio.

## AWS Academy Learner Lab (restricciones)
- Sesión de ~4 h. Credenciales temporales (incluyen `aws_session_token`): copiarlas de **AWS Details** a `~/.aws/credentials` en cada sesión. Si `boto3` da `ExpiredToken`, pedir al usuario renovarlas; no intentar otra cosa.
- Solo región `us-east-1`. No se pueden crear usuarios IAM.
- En EC2 usar el perfil de instancia **`LabInstanceProfile`** (rol `LabRole`) para acceder a S3 sin llaves.
- Elastic IP para URL fija. `docker compose` con `restart: always` para que todo levante al encender la instancia.

## Agentes (delegar por capa)
`data-engineer` · `ml-engineer` · `backend-dev` · `frontend-dev` · `devops-aws`.
Al cerrar cada bloque del plan, pedir revisión a `rubric-reviewer`.
