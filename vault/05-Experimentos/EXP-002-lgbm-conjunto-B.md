---
tags: [experimento]
fecha: 2026-11-28
modelo: LightGBM cuantílico
vigente: true
---
# EXP-002 · LightGBM cuantílico · conjunto B (sin tasa objetivo) — vigente

## Configuración
- Modelo: LightGBM `objective=quantile`, α ∈ {0.1, 0.5, 0.9}, entrenado con ^GSPC + ^IXIC apilados (ETFs excluidos; SPY/VOO→^GSPC, QQQ→^IXIC).
- Target: `target_ret_12m` (log-rendimiento a 252 días).
- Variables (29): conjunto A sin `tasa_objetivo` ni `spread_cetes_objetivo`; excluidos en nivel `close`, `inpc` y `tipo_cambio_fix` (tendencia monótona: el árbol los usaría como reloj de época).
- Periodo train: 1992-11-17 → 2021-11-23.
- Periodo test: 2022-11-25 → 2025-11-25 (753 fechas × 2 índices = 1 506 filas), purga de 252 fechas tras el train (fin 2021-11-23).
- Validación: TimeSeriesSplit walk-forward sobre fechas únicas, 5 folds, gap 252, ventanas de validación de 504 fechas (2011-11 → 2021-11, idénticas para A/B/C).
- Optuna: TPE semilla 42, 30 trials por cuantil, objetivo = pinball media del walk-forward.
- Baseline: cuantiles históricos expansivos por índice usando solo targets realizados (filas ≤ t−252).
- Hiperparámetros: P10: 200 árboles, lr 0.0079, 13 hojas, prof. 5, min_child 300 · P50: 50 árboles, lr 0.0133, 3 hojas, prof. 2, min_child 250 · P90: 150 árboles, lr 0.0072, 9 hojas, prof. 5, min_child 600 (detalle completo en `metadata.json`).

## Métricas
Validación walk-forward (modelo / baseline): pinball media **0.0340** / 0.0372 (−8.7 %) · RMSE 0.1377 / 0.1374 · R² -0.035 / -0.031 · cobertura 0.786 / 0.901

Test (escala log):
| Métrica | Modelo | Baseline |
|---|---|---|
| RMSE (P50) | 0.1353 | 0.1195 |
| R² (P50) | -2.084 | -1.406 |
| Pinball P10 | **0.0401** | 0.0409 |
| Pinball P50 | 0.0561 | 0.0508 |
| Pinball P90 | **0.0119** | 0.0121 |
| Pinball media | 0.0360 | 0.0346 |
| Cobertura P10-P90 (ideal 0.80) | **0.853** | 0.899 |

## Conclusión
- **Se eligió por tener la mejor pinball media en validación**, criterio fijado antes de ver el test.
- **En test no le gana al baseline en la métrica principal:** pinball media de 0.0360 contra 0.0346 (+4 %), y también pierde en RMSE y en la pinball del P50.
- Sí gana en la pinball de P10 y P90. Su cobertura (85 %) está más cerca del 80 % nominal que la del baseline (90 %), y su intervalo es más angosto (ancho simple de 0.50 contra 0.54).
- Por índice gana en ^GSPC (0.0306 contra 0.0320) y pierde en ^IXIC (0.0415 contra 0.0373).
- El R² es negativo en ambos: el test 2022-2025 fue alcista y con poca varianza del target, así que el error lo domina el sesgo.
- SHAP: el P50 solo usa 9 variables macro (fix_ret_12m 40 %, us10y 19 %, cetes28 18 %, …). No usa `indice_ixic`, así que su P50 es igual para los dos índices.
- Riesgo: los niveles de tasas tienen tendencia secular, así que el modelo podría estar condicionando por época. Ver [[EXP-003-lgbm-conjunto-C]].

## Artefacto
`models/v1/` (local) · `metadata.json → comparacion_conjuntos` · S3 pendiente (`s3://<bucket>/models/v1/`).
