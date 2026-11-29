---
tags: [experimento]
fecha: 2026-11-28
modelo: LightGBM cuantílico
vigente: true
---
# EXP-005 · Modelo de producción v2 (conjunto B, todos los datos)

## Configuración
- **Modelo:** LightGBM `objective=quantile` P10/P50/P90. Es el mismo diseño de [[EXP-002-lgbm-conjunto-B]].
- **Variables:** conjunto B, las 29 variables leídas de `models/v1/metadata.json`, incluido `indice_ixic`.
- **Periodo de entrenamiento:** de 1992-11-17 a 2025-11-25, con 8 314 fechas y 16 628 filas (^GSPC + ^IXIC). Incluye el train, la purga y el test de v1.
- **Validación:** ninguna. No se corre Optuna, walk-forward ni test.
- **Hiperparámetros:** copiados tal cual de v1. Se verificó que son idénticos.
- **Baseline:** reentrenado con todos los targets realizados.
- **K-Means:** reentrenado con la misma configuración y k fijo en 3. Los perfiles salen idénticos a los de v1 ([[EXP-004-kmeans-perfiles]]).
- **Comando:** `uv run python -m ml.train_produccion`, o `uv run python -m ml.train --produccion`. Tarda unos 5 s.

## Métricas
**v2 no tiene métricas fuera de muestra propias**, porque se entrenó con todos los datos, incluido el test de v1. Las métricas válidas y reportadas son las de v1 ([[EXP-002-lgbm-conjunto-B]]):

| Métrica (test v1) | Modelo | Baseline |
|---|---|---|
| RMSE (P50) | 0.1353 | 0.1195 |
| R² (P50) | -2.08 | -1.41 |
| Pinball P10 | 0.0401 | 0.0409 |
| Pinball P50 | 0.0561 | 0.0508 |
| Pinball P90 | 0.0119 | 0.0121 |
| Cobertura P10-P90 | 0.853 | 0.899 |

Ejemplo con Monte Carlo (10 000 a 3 años, condiciones al 2026-11-27):
- **SPY:** P10 8 242, P50 12 363, P90 17 583, con 24.6 % de probabilidad de pérdida.
- **CETES28:** 12 070 sin riesgo nominal.

## Conclusión
- Es el **modelo de producción** que sirve la API (`model_version_produccion = "v2"`).
- Su metadata indica `tipo: "produccion"`, `basado_en: "v1"` y `metricas_reportadas.fuente: "v1"`.
- No se usa la mediana híbrida: v1 queda como el modelo evaluado, con su conclusión honesta ([[5-Evaluacion]]).

## Artefacto
`models/v2/` (local) · `s3://<bucket>/models/v2/` (pendiente).
