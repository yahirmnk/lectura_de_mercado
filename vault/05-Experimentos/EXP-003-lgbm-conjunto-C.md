---
tags: [experimento]
fecha: 2026-11-28
modelo: LightGBM cuantílico
vigente: false
---
# EXP-003 · LightGBM cuantílico · conjunto C (B sin niveles de tasas)

## Configuración
- Modelo: LightGBM `objective=quantile`, α ∈ {0.1, 0.5, 0.9}, entrenado con ^GSPC + ^IXIC apilados (ETFs excluidos; SPY/VOO→^GSPC, QQQ→^IXIC).
- Target: `target_ret_12m` (log-rendimiento a 252 días).
- Variables (26): conjunto B sin `cetes28`, `fed_funds` ni `us10y` en nivel; excluidos en nivel `close`, `inpc` y `tipo_cambio_fix` (tendencia monótona: el árbol los usaría como reloj de época).
- Periodo train: 1992-11-17 → 2021-11-23.
- Periodo test: 2022-11-25 → 2025-11-25 (753 fechas × 2 índices = 1 506 filas), purga de 252 fechas tras el train (fin 2021-11-23).
- Validación: TimeSeriesSplit walk-forward sobre fechas únicas, 5 folds, gap 252, ventanas de validación de 504 fechas (2011-11 → 2021-11, idénticas para A/B/C).
- Optuna: TPE semilla 42, 30 trials por cuantil, objetivo = pinball media del walk-forward.
- Baseline: cuantiles históricos expansivos por índice usando solo targets realizados (filas ≤ t−252).
- Hiperparámetros: optimizados para este conjunto (ver `metadata.json`).

## Métricas
Validación walk-forward (modelo / baseline): pinball media 0.0346 / 0.0372 · RMSE 0.1401 / 0.1374 · R² -0.071 / -0.031 · cobertura 0.766 / 0.901

Test (escala log):
| Métrica | Modelo | Baseline |
|---|---|---|
| RMSE (P50) | 0.1434 | 0.1195 |
| R² (P50) | -2.466 | -1.406 |
| Pinball P10 | 0.0406 | 0.0409 |
| Pinball P50 | 0.0578 | 0.0508 |
| Pinball P90 | 0.0120 | 0.0121 |
| Pinball media | 0.0368 | 0.0346 |
| Cobertura P10-P90 (ideal 0.80) | 0.865 | 0.899 |

## Conclusión
- ⚠️ Este conjunto se agregó después de ver el SHAP de una corrida de humo (2 trials) que ya incluía el test. Aun así, la elección se hizo **solo por validación**, y ganó B.
- Es peor que B en validación y en test, y tampoco le gana al baseline en test. Quitar los niveles de tasas no resuelve el problema por sí solo.

## Artefacto
`models/v1/` (local) · `metadata.json → comparacion_conjuntos` · S3 pendiente (`s3://<bucket>/models/v1/`).
