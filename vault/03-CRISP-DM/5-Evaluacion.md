---
tags: [crisp-dm]
fase: 5
actualizado: 2026-11-28
---
# 5 · Evaluación

Detalle de cada corrida en [[Resumen]] (05-Experimentos).

## Modelo vigente
- **Experimento evaluado:** [[EXP-002-lgbm-conjunto-B]]. Es LightGBM cuantílico con el conjunto B, versión `v1`. Las métricas de esta nota son de esta versión.
- **Modelo de producción:** [[EXP-005-lgbm-produccion-v2]], versión `v2`. Usa el mismo conjunto y los mismos hiperparámetros, pero se reentrenó con todos los datos hasta 2025-11. No tiene métricas fuera de muestra propias, así que se reportan las de v1.
- **Test:** del 2022-11-25 al 2025-11-25, con 1 506 filas. Las cifras están en escala log; las simples, entre paréntesis.

| Métrica | Modelo | Baseline |
|---|---|---|
| RMSE (P50) | 0.1353 (0.1631) | **0.1195** (0.1452) |
| R² (P50) | -2.08 (-1.95) | **-1.41** (-1.34) |
| Pinball P10 | **0.0401** | 0.0409 |
| Pinball P50 | 0.0561 | **0.0508** |
| Pinball P90 | **0.0119** | 0.0121 |
| Pinball media | 0.0360 | **0.0346** |
| Cobertura P10-P90 (nominal 80 %) | **85.3 %** | 89.9 % |
| Ancho medio del intervalo (simple) | **0.50** | 0.54 |

- **Contra el baseline, con honestidad:** el modelo **no le gana en test en la métrica principal**. Su pinball media es 4 % peor y también pierde en el P50 (RMSE y pinball).
  - Sí gana en las colas (P10 y P90), su cobertura está más cerca del 80 % nominal y su intervalo es más angosto.
  - En validación walk-forward ganaba en pinball media (0.0340 contra 0.0372, −8.7 %), pero la ventaja no se sostuvo fuera de muestra.
- **Por índice:**
  - En ^GSPC el modelo gana: pinball de 0.0306 contra 0.0320 y cobertura de 89 %.
  - En ^IXIC pierde: 0.0415 contra 0.0373 y cobertura de 82 %.

## K-Means
- **k:** 3 (conservador, moderado y agresivo). Ver [[EXP-004-kmeans-perfiles]].
- **Silueta:** 0.510.
- **Davies-Bouldin:** 0.621, el mejor del rango de k = 2 a 6.
- **Codo:** inercia de 3441 → 1941 → 1339, con el quiebre en k = 3.

## Interpretación para el jurado
- **Que el R² sea negativo no es un error de cálculo.** Rendimientos a 12 meses son casi impredecibles como cifra puntual. Además, el periodo de test (2022-2025) fue alcista y con poca varianza, así que cualquier sesgo domina el error. Por eso el proyecto proyecta **rangos** y no cifras, como se anticipó en [[ADR-001 Proyeccion probabilistica con LightGBM cuantilico]].
- **Valor del modelo frente al promedio histórico:** sus intervalos están mejor calibrados y son más angostos, y reaccionan a las condiciones macro (tipo de cambio y tasas). Pero su mediana no mejora a la del histórico. Es una conclusión honesta y defendible.
- **El K-Means detecta regímenes de mercado.** Los índices pasan entre el 22 % y el 29 % de las ventanas de 3 años en un régimen "agresivo", y CETES nunca. Esto alimenta la narrativa de riesgo para el usuario.
- **Limitaciones:**
  - Las observaciones se traslapan; equivalen a unas 10 independientes por índice en validación.
  - Los niveles de tasas pueden actuar como indicador de la época.
  - El modelo final se entrenó solo con datos hasta 2021-11; habría que reentrenarlo con todo para producción.
  - Los rendimientos no incluyen dividendos.

## Posibles mejoras (si hay tiempo)
- Reentrenar con todos los datos para producción, conservando las métricas de test de `v1`.
- Usar un P50 híbrido: el baseline como mediana y el modelo para las colas.
- Agregar dividendos (índices *total return*) y el efecto del tipo de cambio MXN.

## Acciones individuales (29 nov)
- Test único ([[ADR-008 Regla de validacion tras usar el test]]):
  - MSFT: el modelo supera a su baseline (pinball 0.0494 contra 0.0527).
  - NVDA: se usa el baseline (pinball 0.1299).
  - WALMEX.MX: el modelo elegido pierde contra el baseline (0.0627 contra 0.0542), aunque cubre mejor (80 % contra 61 %).
- Para el jurado: el **sesgo de supervivencia** hace optimistas las proyecciones de las acciones, sobre todo NVDA. Ver [[Sesgo-de-supervivencia]].

## Backtest de estrategia (29 nov)
- En test, la estrategia **empata** con comprar y mantener: el P10 nunca bajó del umbral de −13 %. En validación ganó por un solo episodio (2008-2009). El P10 sirve como filtro de estrés extremo, no como señal de *market timing*. Ver [[EXP-008-estrategia-v1]].

## Corto plazo 1 y 3 meses (29 nov, test único)
- **1m:** el modelo gana al baseline (pinball 0.0108 vs 0.0110). **3m:** pierde por poco (0.0189 vs 0.0186).
- **Cobertura P10-P90 baja en test:** 74.6 % (1m) y 70.7 % (3m) contra 80 % nominal (en validación, 78.8 % y 79.7 %). Los intervalos quedaron demasiado angostos en 2022-2025.
- **Limitación:** la mediana (P50) es idéntica para ^IXIC y ^GSPC en las condiciones actuales (`p50_ixic_menos_gspc_log = 0`); el modelo de P50 está muy regularizado.
- No se recalibró ni se ajustó nada con el test ([[ADR-008 Regla de validacion tras usar el test]]). Ver [[EXP-009-corto-v1]].

## WALMEX.MX
- Se mantiene la alternativa elegida en validación (modelo) aunque pierde en test; se reporta tal cual en la página Modelo.

## K-Means con acciones
- k = 3 por interpretabilidad (k = 6 óptimo por métricas). Ver [[ADR-009 K-Means con acciones k=3 por interpretabilidad]].
