---
tags: [experimento]
fecha: 2026-11-29
modelo: LightGBM cuantílico apilado / baseline por acción
vigente: true
---
# EXP-006 · Acciones individuales (MSFT, NVDA, WALMEX.MX) · `acciones-v1`

## Configuración
- **Target:** `target_ret_12m` (log). WALMEX.MX está en MXN.
- **Alternativas, elegidas solo con walk-forward ([[ADR-008 Regla de validacion tras usar el test]]):**
  - (a) baseline propio de cada acción (cuantiles expansivos con targets realizados hasta t−252);
  - (b) LightGBM apilado de las 3 acciones: conjunto B + 11 variables técnicas + one-hot por acción, 42 variables, Optuna con 20 trials por cuantil;
  - (c) v2 de índices aplicado a la acción, solo como referencia, porque está contaminado: v2 vio esos periodos.
- **Train:** MSFT 1992-11 a 2021-11 (7 309 filas), NVDA 2000-02 a 2021-11 (5 477) y WALMEX 2004-02 a 2021-11 (4 344). La purga es exacta por fila: `fin_target` es anterior al inicio de la validación o del test, porque WALMEX tiene otro calendario.
- **Validación:** 5 folds por fecha, gap 252, 504 fechas por ventana (2011-11 a 2021-11).
- **Hiperparámetros de (b):**
  - q10: 50 árboles, lr 0.0575, 12 hojas, profundidad 4, min_child 1200;
  - q50: 100, 0.0076, 11, 2, 800;
  - q90: 200, 0.0091, 12, 2, 1100.

## Validación (pinball media, log)
| Acción | (a) baseline | (b) apilado | (c) ref. | Elegida |
|---|---|---|---|---|
| MSFT | 0.0519 | **0.0477** | 0.0538 | modelo |
| NVDA | **0.1374** | 0.1543 | 0.1790 | baseline |
| WALMEX.MX | 0.0417 | **0.0409** | 0.0371 | modelo (−2 %, dentro del ruido) |
| Global | **0.0773** | 0.0813 | 0.0905 | — |

## Test (una sola vez; 2022-11-25 a 2025-11-25)
| Acción | Alternativa | RMSE | R² | Pinball media | Cobertura P10-P90 |
|---|---|---|---|---|---|
| MSFT | baseline | 0.1950 | −0.164 | 0.0527 | 0.948 |
| MSFT | **modelo (elegido)** | 0.1894 | −0.098 | **0.0494** | 0.922 |
| NVDA | **baseline (elegido)** | 0.5127 | −0.583 | 0.1299 | 0.691 |
| WALMEX.MX | baseline | 0.2069 | −4.506 | **0.0542** | 0.611 |
| WALMEX.MX | **modelo (elegido)** | 0.2458 | −6.767 | 0.0627 | 0.800 |

## Conclusión
- **MSFT:** el modelo supera a su baseline en test, con un 6 % menos de pinball y mejores RMSE y R².
- **NVDA:** se usa el baseline; el modelo no lo superó en validación.
- **WALMEX.MX:** la elección (modelo, que ganó por 2 % en validación) fue frágil. En test **pierde** contra el baseline (+16 % de pinball), aunque cubre mejor (80 % contra 61 %). Se reporta tal cual y no se reajusta.
- Globalmente, el modelo apilado no supera al baseline en validación. Está dominado por variables macro y los indicadores de acción pesan poco.
- **Sesgo de supervivencia:** el baseline de NVDA (P50 de alrededor de +40 % al año) y el de MSFT (alrededor de +22 %) provienen de historias excepcionales, así que sus proyecciones son optimistas. Ver [[Sesgo-de-supervivencia]].
- **Monte Carlo** (10 000 a 3 años; año 1 con la alternativa elegida, años siguientes con el baseline propio):
  - MSFT: P50 17 719 USD, probabilidad de pérdida 11.6 %.
  - NVDA: P50 26 660 USD, probabilidad de pérdida 16.8 %.
  - WALMEX: P50 14 078 MXN, probabilidad de pérdida 16.7 %.
- **Nota de moneda:** los precios de las acciones están ajustados (`auto_adjust`), así que **incluyen los dividendos reinvertidos**, a diferencia de ^GSPC e ^IXIC, que son índices de precio.

## Artefacto
`models/acciones-v1/` (evaluado) y `models/acciones-v1-prod/` (producción, todos los datos, mismos hiperparámetros). Comando: `uv run python -m ml.train_acciones [--produccion]`.
