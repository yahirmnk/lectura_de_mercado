---
tags: [experimento]
fecha: 2026-11-29
modelo: Backtest · LightGBM cuantílico P10 fuera de muestra
vigente: true
---
# EXP-008 · Backtest de estrategia cuantitativa (`estrategia-v1`)

## Configuración
- **Regla:** cada fin de mes, invertir en el índice si el **P10 predicho** del rendimiento a h días supera un umbral; si no, quedarse en **CETES 28**. Costo de 0.1 % por operación.
- **Predicciones fuera de muestra:** LightGBM cuantílico α = 0.1 con walk-forward expansivo. Se reentrena cada 12 meses solo con targets ya realizados (purga = h). Variables: conjunto T (B + técnicas). Hiperparámetros **fijos a priori**, sin Optuna: 200 árboles, lr 0.03, 7 hojas, profundidad 3, min_child 500, subsample y colsample 0.5, λ 10. Se verificó que no hay look-ahead (0 violaciones).
- **Moneda:** el caso principal está en **MXN** (índice convertido con el FIX y CETES en MXN). La sensibilidad en USD es aproximada, porque CETES sigue en MXN. ^GSPC e ^IXIC son índices de precio, sin dividendos.
- **Elección solo con validación ([[ADR-008 Regla de validacion tras usar el test]]):** horizonte (1m o 3m) y umbral (de −15 % a +2 % en pasos de 0.5 %). Criterio: Sharpe en MXN de validación, suavizado entre umbrales vecinos, con una penalización de 0.1 por cada operación al año por encima de 4.
- **Periodos:** validación de 2004-12 a 2022-08 (212 meses); test de 2022-11 a 2025-10 (35 meses, evaluado una vez).

## Elección (validación)
| Activo | Horizonte | Umbral | Puntaje de validación |
|---|---|---|---|
| ^GSPC (principal) | 1m | P10 > −13.0 % | 0.459 (3m: 0.394) |
| ^IXIC | 1m | P10 > −13.5 % | 0.550 (3m: 0.518) |

Rejilla de ^GSPC a 1m (Sharpe MXN, número de operaciones):

| Umbral | Sharpe | Operaciones |
|---|---|---|
| −15 % | 0.40 | 1 (siempre invertido) |
| **−13 %** | **0.46** | 3 |
| −10 % | 0.36 | 7 |
| −5 % | 0.16 | 29 |
| −3 % | 0.14 | 63 |

Los umbrales moderados empeoran el resultado.

## Métricas · ^GSPC en MXN
| Periodo | Estrategia | Comprar y mantener | 100 % CETES |
|---|---|---|---|
| Validación: rendimiento anual / volatilidad / Sharpe / caída máxima / operaciones | +11.28 % / 12.46 % / 0.46 / −28.5 % / 3 | +10.54 % / 12.68 % / 0.40 / −33.6 % / 1 | +5.89 % / 0.56 % / — / 0 % / 0 |
| **Test** (única evaluación) | +17.58 % / 12.70 % / 0.53 / −12.3 % / 1 | **idéntico** | +10.82 % / 0.40 % / — / 0 % / 0 |

- **Sensibilidad en USD, validación:** estrategia +7.77 % (Sharpe 0.19, caída máxima −42.2 %) contra comprar y mantener +6.92 % (0.14, −52.6 %).
- **^IXIC:**
  - Validación en MXN: estrategia +14.16 % (Sharpe 0.56) contra comprar y mantener +13.78 % (0.53).
  - Test: idéntico a comprar y mantener, con +26.37 % en MXN.

## Conclusión (honesta)
- **En test, la estrategia empata con comprar y mantener; no le gana.** El P10 más bajo de ^GSPC en test fue −10.1 %, así que nunca activó el umbral de −13 % y se mantuvo 100 % invertida. Ambas superan a CETES.
- La ventaja en validación viene de **un solo episodio**: la estrategia salió del índice de diciembre de 2008 a febrero de 2009. Además está sobreestimada, porque el umbral se eligió en ese mismo periodo.
- **Lectura:** el P10 sirve, como mucho, como **filtro de estrés extremo**. Como señal mensual de *market timing* no agrega valor después de costos. Es un hallazgo útil y defendible ante el jurado.
- **Nota de proceso:** el backtest se ejecutó dos veces con la misma configuración congelada. La segunda vez fue solo para corregir el texto de la conclusión ("no gana" pasó a "empata"); es determinista, con la misma elección y las mismas métricas.

## Artefacto
`models/estrategia-v1/`: `predicciones_oos`, `curvas`, `rejilla_validacion` y `metadata.json`. Comando: `uv run python -m ml.estrategia` (unos 4 s).
