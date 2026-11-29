---
tags: [crisp-dm]
fase: 4
actualizado: 2026-11-28
---
# 4 · Modelado

Decisión: [[ADR-001 Proyeccion probabilistica con LightGBM cuantilico]]. Código en `ml/` (`uv run python -m ml.train`, unos 72 s). Artefactos en `models/v1/`.

## Datos de entrenamiento
- Solo ^GSPC e ^IXIC, apilados y con el indicador `indice_ixic`. Los ETFs no entran al entrenamiento para no duplicar observaciones. Al predecir, SPY y VOO usan el modelo con las variables de ^GSPC, y QQQ las de ^IXIC.
- Target: `target_ret_12m` en log-rendimiento. Se pasa a rendimiento simple (`exp(x) − 1`) solo al mostrar resultados y en Monte Carlo.
- Variables excluidas en todos los conjuntos: `close`, `inpc` y `tipo_cambio_fix` en nivel. Tienen tendencia casi monótona, así que el árbol las usaría como reloj de la época y no como señal.
- Conjuntos comparados:
  - **A**: todas las variables, desde 2008.
  - **B**: sin `tasa_objetivo` ni `spread_cetes_objetivo`, desde 1992.
  - **C**: B sin los niveles de tasas.
- **Se eligió B por tener la mejor pinball media en validación** (0.0340, contra 0.0344 de A y 0.0346 de C). Ver [[EXP-001-lgbm-conjunto-A]], [[EXP-002-lgbm-conjunto-B]] y [[EXP-003-lgbm-conjunto-C]].

## Esquema de validación
- **Test:** 2022-11-25 → 2025-11-25, los últimos 3 años con target disponible.
- **Purga:** 252 fechas entre el fin del train (2021-11-23) y el inicio del test, para que los targets de 12 meses no se traslapen.
- **Walk-forward:** `TimeSeriesSplit` sobre **fechas únicas** (nunca por fila), con 5 folds, `gap=252` y ventanas de validación de 504 fechas. Las ventanas son idénticas para todos los conjuntos.
- Optuna y la selección de conjunto usan solo el train. El test se evalúa una sola vez.

## Baseline
Cuantiles históricos expansivos (P10, P50 y P90) de `target_ret_12m` por índice. Solo usan targets ya realizados en *t*, es decir, filas hasta t − 252. ^GSPC tiene datos desde 1928 e ^IXIC desde 1971.

## Supervisado: LightGBM cuantílico
- **Función de pérdida (pinball):** L_τ(y, ŷ) = max(τ(y − ŷ), (τ − 1)(y − ŷ)), con τ ∈ {0.1, 0.5, 0.9}. Se entrena un modelo por cuantil.
- **Supuestos:** los rendimientos tienen colas pesadas (curtosis de 6 a 19) y no son estacionarios. Por eso se usan cuantiles en lugar de media ± σ, validación walk-forward y regularización fuerte, porque las observaciones diarias se traslapan en un 99.6 % (251 de 252 días).
- Las predicciones se ordenan por fila para garantizar P10 ≤ P50 ≤ P90.
- **Hiperparámetros (Optuna, TPE con semilla 42, 30 trials por cuantil, objetivo: pinball del walk-forward):**

| Cuantil | Árboles | Learning rate | Hojas | Profundidad | min_child_samples | subsample | colsample | λ L2 |
|---|---|---|---|---|---|---|---|---|
| P10 | 200 | 0.0079 | 13 | 5 | 300 | 0.50 | 0.33 | 9.26 |
| P50 | 50 | 0.0133 | 3 | 2 | 250 | 0.35 | 0.53 | 2.51 |
| P90 | 150 | 0.0072 | 9 | 5 | 600 | 0.38 | 0.37 | 47.4 |

- **SHAP del P50 (media de |SHAP|):** fix_ret_12m 40 %, us10y 19 %, cetes28 18 %, spread_mx_us 8 %, inflacion_anual 6 %, fed_funds 3 %, tasa_real_mx 3 %, inflacion_mensual 3 % y vix 1 %. Las demás variables valen 0.

## No supervisado: K-Means
- **Observaciones:** ventanas de 3 años por instrumento, con avance mensual desde 2000 (1 606 en total), incluido CETES 28.
- **Variables (estandarizadas):** CAGR, volatilidad, drawdown máximo y Sharpe.
- **k = 3:** el codo cae en 3, tiene el mejor Davies-Bouldin (0.621) y su Silueta (0.510) prácticamente empata con k = 2. Los perfiles son conservador, moderado y agresivo. Ver [[EXP-004-kmeans-perfiles]].

## Monte Carlo
- `ml.montecarlo.simular(monto, plazo_anios, instrumento)` usa 10 000 simulaciones con semilla 42.
- **Método:**
  - Año 1 con los cuantiles del modelo bajo las condiciones actuales.
  - Años 2 en adelante con los cuantiles históricos incondicionales (baseline).
  - Cada año usa una distribución *split-normal* en log-rendimiento que reproduce P10, P50 y P90. Los años se componen como independientes (i.i.d.).
  - Un tramo fraccionario escala la mediana por *f* y la dispersión por √*f*.
- **Por qué el P50 sube más el primer año (≈ +11 %) que los siguientes (≈ 6 % anual):** no es un error. Se comprobó el 2026-11-28 con 10 000 USD en SPY a 5 años.
  - El año 1 usa el modelo, que hoy es algo más optimista que el histórico: mediana de +11.4 % contra +9.6 % del baseline.
  - Esa diferencia explica poco. Simulando los 5 años solo con el baseline, el P50 queda casi igual: 13 872 contra 13 943.
  - La causa principal es la **asimetría negativa** de los rendimientos anuales: hay caídas fuertes ocasionales. La mediana de un año aislado es de alrededor de +9-11 %. Al encadenar años, el escenario central converge al crecimiento compuesto promedio, de alrededor de 6-7 % anual, que coincide con el crecimiento histórico del precio del S&P 500 sin dividendos.
  - La explicación quedó en el texto de "Supuestos del cálculo" que devuelve la API.
- **CETES 28:** se reinvierte la tasa vigente, sin riesgo de mercado. También se reporta el valor real descontando la inflación.
- **Salida:** P10, P50 y P90 del valor final, la probabilidad de pérdida y las trayectorias para graficar.
- **Supuestos:** precios en USD sin dividendos (subestima alrededor de 1.5 % al año), sin tipo de cambio, comisiones ni ISR. QQQ se aproxima con el Nasdaq Composite.

## Mejoras del 29 nov (rama `mejoras`)
- **Horizonte corto (1 y 3 meses):** `ml/train_corto.py`, con conjuntos con variables técnicas elegidos por validación. ⛔ El entrenamiento real está pendiente de aprobación del usuario. Ver [[Mejoras-noche]].
- **Acciones individuales:** baseline propio contra LightGBM apilado, elegido por acción con walk-forward → [[EXP-006-acciones-v1]]. K-Means con acciones (k = 6) → [[EXP-007-kmeans-con-acciones]].
- **Backtest de estrategia** (índice si P10 a 1m > umbral, si no CETES): predicciones fuera de muestra con walk-forward expansivo y hiperparámetros fijos → [[EXP-008-estrategia-v1]].
- **Corto plazo 1m/3m** (29 nov): conjunto TI elegido por validación, Optuna 30 trials → [[EXP-009-corto-v1]].
- **K-Means con acciones:** k = 3 fijado por interpretabilidad, centroides sin acciones; k = 6 era el óptimo por métricas → [[ADR-009 K-Means con acciones k=3 por interpretabilidad]].
