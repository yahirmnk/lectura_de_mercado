---
tags: [experimento]
fecha: 2026-11-29
modelo: LightGBM cuantílico · horizontes cortos 1m y 3m
vigente: true
---
# EXP-009 · Modelo de corto plazo 1 y 3 meses (`corto-v1` / `corto-v1-prod`)

## Configuración
- **Target:** log-rendimiento a 21 días hábiles (1m) y 63 (3m) de ^GSPC e ^IXIC; los ETFs usan el modelo de su índice.
- **Candidatos:** conjuntos M (macro + mercado, B), T (B + 11 técnicas), TI (T + interacciones `ixic_x_*`) y TC (C + técnicas).
- **Validación ([[ADR-008 Regla de validacion tras usar el test]]):** `TimeSeriesSplit` por fecha única, 5 folds de 504 fechas, gap = horizonte, Optuna TPE (seed 42) con 30 trials por cuantil y horizonte. Conjunto y criterio: menor pinball media en validación.
- **Elegido:** **TI** en ambos horizontes (48 variables).
- **Test único:** 2022-11-25 → 2025-11-25, configuración congelada. Purga = horizonte.
- **Producción:** `corto-v1-prod`, mismos hiperparámetros y todas las filas con target. Lo entrenó el usuario el 29 nov (unos 5.5 min el evaluado).

## Métricas (modelo vs baseline de cuantiles históricos)
| Horizonte | Periodo | Grupo | Pinball modelo | Pinball baseline | Cobertura modelo | Cobertura baseline | RMSE (log) | R² (log) |
|---|---|---|---|---|---|---|---|---|
| 1m | validacion | global | 0.0107 | 0.0114 | 78.8% | 85.7% | 0.0493 | -0.012 |
| 1m | test | global | 0.0108 | 0.0110 | 74.6% | 86.1% | 0.0441 | -0.012 |
| 1m | test | ^GSPC | 0.0091 | 0.0093 | 75.3% | 88.7% | 0.0365 | -0.002 |
| 1m | test | ^IXIC | 0.0125 | 0.0127 | 74.0% | 83.5% | 0.0507 | -0.023 |
| 3m | validacion | global | 0.0172 | 0.0184 | 79.7% | 89.5% | 0.0747 | -0.014 |
| 3m | test | global | 0.0189 | 0.0186 | 70.7% | 85.9% | 0.0735 | -0.119 |
| 3m | test | ^GSPC | 0.0157 | 0.0156 | 71.3% | 87.5% | 0.0588 | -0.079 |
| 3m | test | ^IXIC | 0.0220 | 0.0215 | 70.0% | 84.2% | 0.0857 | -0.161 |

## Conclusión (honesta)
- **1m:** el modelo **gana** al baseline en test (pinball 0.0108 vs 0.0110, −1.7 %). La ventaja es pequeña.
- **3m:** el modelo **pierde por poco** en test (0.0189 vs 0.0186, +1.7 %), aunque en validación ganaba (0.0172 vs 0.0184).
- **Cobertura P10-P90 baja en test:** 74.6 % (1m) y 70.7 % (3m), contra 80 % nominal. En validación estaba cerca de lo nominal (78.8 % y 79.7 %). Los intervalos del modelo son más angostos que los del baseline (que cubre ~86 %) y en 2022-2025 resultaron demasiado optimistas. **No se recalibró con el test.**
- **Mediana idéntica entre índices:** en las condiciones actuales `p50_ixic_menos_gspc_log = 0` en 1m y 3m. El modelo de P50 quedó muy regularizado (50 árboles, `learning_rate` ≈ 0.006–0.009, profundidad 2, `reg_lambda` alto: 1m 48.8, 3m 32.9) y casi no distingue entre índices; la diferencia entre ambos viene de P10 y P90. Esto se ve en el Simulador: S&P 500 y Nasdaq tienen el mismo escenario central a corto plazo.
- R² negativo en todos los casos: a 1-3 meses domina el ruido; por eso se reportan escenarios.
- SHAP top (1m): fix_ret_12m, us10y, fed_funds, drawdown_12m, fix_ret_1m. (3m): fix_ret_12m, us10y, fed_funds, inflacion_anual, cetes28. Las técnicas casi no aparecen; pesan tipo de cambio y tasas.

## Dónde se reporta
`/modelo/metricas` → sección `corto`; página **Modelo** → "Corto plazo · 1 y 3 meses · test único" con la nota de la mediana.

## Artefacto
`models/corto-v1/` (evaluado) y `models/corto-v1-prod/` (servido). Comandos: `uv run python -m ml.train_corto` y `uv run python -m ml.train_corto --produccion`.
