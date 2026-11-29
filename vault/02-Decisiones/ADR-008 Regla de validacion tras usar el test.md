---
tags: [adr]
estado: aceptada
fecha: 2026-11-29
---
# ADR-008 · Regla de validación: el test 2022-11 → 2025-11 ya se usó

## Contexto
El periodo de test de la v1 (2022-11-25 → 2025-11-25) ya se evaluó y sus resultados se conocen ([[EXP-002-lgbm-conjunto-B]]). Si las mejoras nuevas (horizontes cortos, acciones individuales, estrategia) se ajustan mirando ese periodo, sus métricas de test quedarían optimistas por **sobreajuste al conjunto de prueba**, aunque no se entrene con él.

## Decisión
- **Toda decisión nueva se toma solo con validación walk-forward sobre el train:** variables, hiperparámetros, umbrales y elección entre alternativas.
  - Folds por fecha única (nunca por fila).
  - `gap` igual al horizonte del target: 21 días para 1 mes, 63 para 3 meses y 252 para 12 meses.
  - Purga igual al horizonte entre el train y el test.
- **El test se evalúa una sola vez, al final de cada mejora**, con la configuración ya congelada. Si el resultado es malo, se reporta tal cual; no se vuelve a ajustar con él.
- Cada experimento registra explícitamente qué se decidió con validación y cuál fue la única evaluación en test.
- Si una mejora necesitara un nuevo periodo de prueba "limpio", solo podría ser posterior a 2025-11, y hoy no hay suficiente historia con target disponible.

## Consecuencias
- Las métricas de test de las mejoras son comparables con las de la v1 y siguen siendo honestas.
- El costo es que las decisiones dependen de pocas ventanas de validación, que son ruidosas. Se documenta en cada EXP.
