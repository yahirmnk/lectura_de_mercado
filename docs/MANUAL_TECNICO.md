# Manual técnico · ProyectaIA

Sistema de proyección probabilística de rendimientos en instrumentos financieros mediante machine learning.
Metodología: **CRISP-DM** (notas por fase en `vault/03-CRISP-DM/`). Decisiones de diseño: `vault/02-Decisiones/` (ADR-001 a ADR-010).

---

## 1. Arquitectura

| Capa | Componente | Tecnología |
|---|---|---|
| Fuentes | Mercados de EE. UU., México y macroeconomía | Yahoo Finance (`yfinance`), API SIE de Banxico, FRED |
| ETL | Extracción, limpieza, variables, carga | Python, pandas, pyarrow (`etl/`) |
| Data Warehouse | Crudos, procesados y artefactos | AWS S3 (`raw/`, `processed/`, `models/`) |
| Modelado | Regresión cuantílica, clustering, simulación | LightGBM, scikit-learn, Optuna, SHAP (`ml/`) |
| Persistencia | Usuarios, simulaciones, predicciones, bitácoras | PostgreSQL 16 + SQLAlchemy 2 + Alembic |
| Backend | API REST documentada | FastAPI + Pydantic v2 + Uvicorn (`api/`) |
| LLM | Explicación en lenguaje natural | Gemini (`google-genai`), con plantilla de respaldo |
| Frontend | Dashboard con storytelling | Streamlit + Plotly (`app/`) |
| Infraestructura | Contenedores en la nube | Docker Compose en AWS EC2 (Ubuntu) |

Flujo: el ETL deja los datos en `data/` y S3 → el entrenamiento produce artefactos `.joblib` → la API los carga **una sola vez** al iniciar → Streamlit consume la API por HTTP → cada simulación se guarda en PostgreSQL.

## 2. Datos (ETL)

**Fuentes y series**
| Fuente | Series |
|---|---|
| Yahoo Finance | ^GSPC, ^IXIC, SPY, QQQ, VOO, ^VIX, MSFT, NVDA, WALMEX.MX (precios ajustados) |
| Banxico SIE | SF43936 CETES 28, SF61745 tasa objetivo, SF43718 tipo de cambio FIX, SP1 INPC |
| FRED | FEDFUNDS (tasa de la Fed), DGS10 (bono a 10 años) |

**Proceso** (`uv run python -m etl.pipeline`)
1. **Extracción** con reintentos y consultas por bloques (`etl/extract.py`, `etl/http.py`).
2. **Limpieza** (`etl/clean.py`): duplicados, nulos documentados y atípicos marcados con MAD robusto. Las crisis (1987, 2008, 2020) **no se borran**: son información real del riesgo.
3. **Variables sin look-ahead** (`etl/features.py`, ADR-005): cada dato macro se coloca en su **fecha de publicación** (p. ej., INPC + 15 días) y se alinea con `merge_asof` hacia atrás. Variables: rendimientos 1–12 meses, volatilidad, drawdown, distancia a medias móviles, momentum, VIX, tasas, inflación, diferenciales y 11 indicadores técnicos (RSI, beta, correlación, etc.).
4. **Objetivos**: log-rendimiento futuro a 1, 3, 6 y 12 meses; las últimas `h` filas quedan vacías porque su futuro aún no existe.
5. **Carga**: parquet local (`data/raw`, `data/processed`) y S3 (`python -m scripts.s3_sync subir`).

## 3. Modelos

### 3.1 Supervisado: LightGBM de regresión cuantílica (ADR-001)
- Un modelo por cuantil (P10, P50, P90); pérdida *pinball* `L_τ(y, ŷ) = max(τ(y−ŷ), (τ−1)(y−ŷ))`.
- **Supuestos**: rendimientos con colas pesadas y no estacionarios → cuantiles en lugar de media ± σ y validación temporal.
- **Validación**: `TimeSeriesSplit` walk-forward (5 folds) con *gap* igual al horizonte, sin barajar. Partición temporal: train hasta 2022-10, **test 2022-11 → 2025-11**, evaluado una sola vez (ADR-008).
- **Optimización**: Optuna (TPE, 30 trials por cuantil) sobre la validación.
- **Baseline obligatorio**: cuantiles históricos expansivos.
- **Producción**: v2 reentrenada con todos los datos y los mismos hiperparámetros; las métricas válidas son las de v1.

### 3.2 No supervisado: K-Means (ADR-009)
- Ventanas móviles de 3 años por instrumento: rendimiento anual, volatilidad, caída máxima y Sharpe (estandarizados).
- k evaluado con Codo, Silueta y Davies-Bouldin; **k = 3** (conservador, moderado, agresivo) por interpretabilidad. Las acciones se clasifican con el modelo ya ajustado.

### 3.3 Monte Carlo
10 000 escenarios del monto y plazo del usuario a partir de los cuantiles del modelo; devuelve P10/P50/P90 del valor final y la probabilidad de pérdida (`ml/montecarlo.py`).

### 3.4 Backtest de estrategia cuantitativa (EXP-008)
Regla mensual: invertir en el índice si el P10 predicho a 1 mes es mayor a −13 %; si no, CETES. Predicciones fuera de muestra, costo de 0.1 % por operación, umbral elegido solo en validación.

## 4. Resultados (test 2022-11 → 2025-11)

| Modelo | Métrica principal | Modelo | Baseline | Lectura |
|---|---|---|---|---|
| 12 meses (EXP-002) | Pinball media | 0.0360 | **0.0346** | Pierde en la mediana; **gana en P10 y P90**, con intervalos más angostos y cobertura 85.3 % (meta 80 %) |
| 12 meses | RMSE / R² (P50) | 0.1353 / −2.08 | 0.1195 / −1.41 | R² negativo en ambos: predecir la mediana del mercado es muy difícil |
| 1 mes (EXP-009) | Pinball media | **0.0108** | 0.0110 | Gana |
| 3 meses (EXP-009) | Pinball media | 0.0189 | **0.0186** | Empata (pierde por poco) |
| K-Means (EXP-004) | Silueta / Davies-Bouldin | 0.510 / 0.621 | — | k = 3 |
| Estrategia (EXP-008) | Rendimiento anual (MXN) | 17.6 % | 17.6 % | Empata con comprar y mantener; en validación ganó (Sharpe 0.46 vs 0.40) |

Conclusión técnica: el valor del modelo está en **estimar el riesgo** (colas y rangos), no en adivinar la mediana. Todos los resultados se reportan sin ajustar nada con el test.

## 5. Base de datos

| Tabla | Uso |
|---|---|
| `usuarios` | Usuarios anónimos y su perfil de riesgo (sin datos personales) |
| `instrumentos` | Catálogo con moneda, tipo y perfil K-Means |
| `simulaciones` | Cada simulación: entrada, P10/P50/P90, probabilidad de pérdida, nota de moneda |
| `predicciones` | Cuantiles por horizonte asociados a una simulación |
| `etl_runs` | Bitácora de corridas del ETL |
| `modelos` | Versiones, métricas y ruta en S3 |

Migraciones: `uv run alembic upgrade head` (en Docker se aplican solas al arrancar la API).

## 6. API (FastAPI)
Documentación interactiva en `/docs` (Swagger) y `/redoc`.

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/salud` | Estado de la API, del modelo, de la BD y horizontes disponibles |
| GET | `/instrumentos` | Catálogo con perfil de riesgo |
| GET | `/mercado/resumen` | Indicadores de México y cierres para la página de Inicio |
| GET | `/simulaciones/horizontes` | Horizontes disponibles (12 m, 3 m, 1 m) |
| POST | `/simulaciones` | Monto, plazo, instrumento y horizonte → escenarios; se guarda en la BD |
| GET | `/simulaciones/{id}` | Consulta una simulación |
| POST | `/explicacion` | Explicación en lenguaje natural (Gemini o plantilla), en `es` o `en` |
| GET | `/modelo/metricas` | Métricas del modelo contra el baseline, K-Means y SHAP |
| GET | `/estrategia/backtest` | Backtest de la estrategia en MXN o USD |

Validación con Pydantic (monto > 0, plazo válido, instrumento existente); errores con `HTTPException` y mensajes claros.

## 7. Interfaz (Streamlit)
Páginas: **Inicio** (el problema), **Simulador**, **Comparador**, **Asistente IA** y, para el jurado, **Estrategia** y **Modelo**. Incluye modo claro/oscuro, idioma ES/EN, filtros dinámicos, íconos Material, indicadores ▲▼ además del color y el aviso legal fijo. Todos los datos vienen de la API.

## 8. Gobernanza ética y privacidad
- **Aviso permanente**: "Herramienta educativa. No constituye asesoría financiera."
- **Datos personales mínimos** (LFPDPPP): usuarios anónimos, sin nombre ni CURP.
- **LLM**: a Gemini solo se envían los números de la simulación, nunca datos personales. En el nivel gratuito Google puede usar esos datos para mejorar sus productos (ADR-004).
- **Sesgos documentados**: sesgo de supervivencia al elegir acciones exitosas (MSFT, NVDA) y diferencia de moneda (USD sin dividendos ni tipo de cambio vs CETES en MXN), visibles en la interfaz.
- **Honestidad metodológica**: test evaluado una sola vez (ADR-008); los resultados desfavorables se reportan.
- **Secretos**: `.env` fuera de Git y de la imagen Docker; en EC2 el acceso a S3 es por perfil de instancia, sin llaves.

## 9. Operación
- **Local**: ver `README.md` (inicio rápido).
- **Nube**: ver `docs/DESPLIEGUE.md`.
- **Pruebas**: `uv run pytest` (más de 300 pruebas) y `uv run ruff check .`.
- **Actualizar datos y modelos**: `python -m etl.pipeline` → `python -m ml.train_produccion` → `python -m scripts.s3_sync subir` → en el servidor, borrar `models/` y reiniciar la API.
