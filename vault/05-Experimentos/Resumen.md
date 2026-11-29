---
tags: [experimentos]
---
# Resumen de experimentos

| ID | Fecha | Modelo | Validación | RMSE | R² | Pinball P50 | Cobertura P10-P90 | vs baseline | Vigente |
|---|---|---|---|---|---|---|---|---|---|
| [[EXP-001-lgbm-conjunto-A\|EXP-001]] | 2026-11-28 | LGBM cuantílico, set A (2008+) | WF 5 folds gap 252 · pinball 0.0344 (base 0.0372) | 0.1780 | -4.34 | 0.0792 | 0.926 | ❌ pierde en test (0.0412 vs 0.0346) | No |
| [[EXP-002-lgbm-conjunto-B\|EXP-002]] | 2026-11-28 | LGBM cuantílico, set B (1992+) | WF · pinball **0.0340** (base 0.0372) | 0.1353 | -2.08 | 0.0561 | 0.853 | ⚠️ pierde en pinball media de test (0.0360 vs 0.0346); gana en P10/P90 y cobertura | **Sí** |
| [[EXP-003-lgbm-conjunto-C\|EXP-003]] | 2026-11-28 | LGBM cuantílico, set C (sin niveles de tasas) | WF · pinball 0.0346 (base 0.0372) | 0.1434 | -2.47 | 0.0578 | 0.865 | ❌ pierde en test (0.0368 vs 0.0346) | No |
| [[EXP-004-kmeans-perfiles\|EXP-004]] | 2026-11-28 | K-Means k=3 | Silueta 0.510 · DB 0.621 | — | — | — | — | — | **Sí** |
| [[EXP-005-lgbm-produccion-v2\|EXP-005]] | 2026-11-28 | LGBM cuantílico, set B, **producción v2** (todos los datos) | Sin validación propia (hiperparámetros de v1) | — | — | — | — | Métricas válidas: las de EXP-002 | **Sí (producción)** |
| [[EXP-006-acciones-v1\|EXP-006]] | 2026-11-29 | Acciones: apilado (MSFT, WALMEX) / baseline (NVDA) | WF · pinball global 0.0813 contra 0.0773 del baseline | MSFT 0.189 | MSFT -0.10 | — | MSFT 0.92 | MSFT gana en test; WALMEX pierde | **Sí** |
| [[EXP-007-kmeans-con-acciones\|EXP-007]] | 2026-11-29 | K-Means k=6 con acciones | Silueta 0.455 · DB 0.699 | — | — | — | — | Etiquetas cambian; revisar | Sí (acciones-v1-prod) |
| [[EXP-008-estrategia-v1\|EXP-008]] | 2026-11-29 | Backtest: índice si P10(1m) > −13 %, si no CETES | WF expansivo · Sharpe MXN 0.46 contra 0.40 de comprar y mantener | — | — | — | — | Test: empata con comprar y mantener (nunca se activó) | Sí |
| [[EXP-009-corto-v1\|EXP-009]] | 2026-11-29 | LGBM cuantílico corto 1m / 3m, set TI | WF gap = h · pinball 1m 0.0107 (base 0.0114), 3m 0.0172 (base 0.0184) | 0.0441 / 0.0735 | -0.01 / -0.12 | 0.0169 / 0.0285 | 0.746 / 0.707 | 1m ✅ gana (0.0108 vs 0.0110); 3m ❌ pierde por poco (0.0189 vs 0.0186); cobertura baja | **Sí** |

Baseline en test (cuantiles históricos expansivos): RMSE 0.1195 · R² -1.41 · pinball P50 0.0508 · pinball media 0.0346 · cobertura 0.899. Las métricas de test están en escala log.

Plantilla: [[_plantillas/Experimento]]
