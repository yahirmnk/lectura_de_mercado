---
tags: [experimento]
fecha: 2026-11-28
modelo: LightGBM cuantílico
vigente: false
---
# EXP-001 · LightGBM cuantílico · conjunto A (con tasa objetivo)

## Configuración
- Modelo: LightGBM `objective=quantile`, α ∈ {0.1, 0.5, 0.9}, entrenado con ^GSPC + ^IXIC apilados (ETFs excluidos; SPY/VOO→^GSPC, QQQ→^IXIC).
- Target: `target_ret_12m` (log-rendimiento a 252 días).
- Variables (31): todas las de `columnas_explicativas` + `indice_ixic`, incluidas `tasa_objetivo` y `spread_cetes_objetivo`; excluidos en nivel `close`, `inpc` y `tipo_cambio_fix` (tendencia monótona: el árbol los usaría como reloj de época).
- Periodo train: 2008-01-22 → 2021-11-23.
- Periodo test: 2022-11-25 → 2025-11-25 (753 fechas × 2 índices = 1 506 filas), purga de 252 fechas tras el train (fin 2021-11-23).
- Validación: TimeSeriesSplit walk-forward sobre fechas únicas, 5 folds, gap 252, ventanas de validación de 504 fechas (2011-11 → 2021-11, idénticas para A/B/C).
- Optuna: TPE semilla 42, 30 trials por cuantil, objetivo = pinball media del walk-forward.
- Baseline: cuantiles históricos expansivos por índice usando solo targets realizados (filas ≤ t−252).
- Hiperparámetros: optimizados para este conjunto (ver `metadata.json`).

## Métricas
Validación walk-forward (modelo / baseline): pinball media 0.0344 / 0.0372 · RMSE 0.1273 / 0.1374 · R² 0.115 / -0.031 · cobertura 0.757 / 0.901

Test (escala log):
| Métrica | Modelo | Baseline |
|---|---|---|
| RMSE (P50) | 0.1780 | 0.1195 |
| R² (P50) | -4.342 | -1.406 |
| Pinball P10 | 0.0320 | 0.0409 |
| Pinball P50 | 0.0792 | 0.0508 |
| Pinball P90 | 0.0123 | 0.0121 |
| Pinball media | 0.0412 | 0.0346 |
| Cobertura P10-P90 (ideal 0.80) | 0.926 | 0.899 |

## Conclusión
- Gana al baseline en validación (−7.6 % en pinball) pero **pierde fuerte en test** (+19 %), con un P50 muy sesgado. La historia corta (desde 2008) cubre pocos regímenes. No se eligió.

## Artefacto
`models/v1/` (local) · `metadata.json → comparacion_conjuntos` · S3 pendiente (`s3://<bucket>/models/v1/`).
