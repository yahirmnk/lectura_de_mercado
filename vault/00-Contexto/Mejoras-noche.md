---
tags: [contexto, plan]
inicio: 2026-11-29 00:15
rama: mejoras
---
# Mejoras nocturnas (29 nov) · memoria de avance

> **Si la sesión se cortó:** lee este archivo, revisa `git log --oneline -10` en la rama `mejoras` y continúa con el primer paso sin marcar.
> **Reglas:**
> - Trabajar solo en la rama `mejoras`. Sin push, sin AWS y sin tocar `main`.
> - Validación solo walk-forward; test una sola vez por mejora ([[ADR-008 Regla de validacion tras usar el test]]).
> - Al terminar cada mejora: pytest y ruff en verde, EXP, bitácora, CRISP-DM, este archivo y commit.
> - Si una mejora falla dos veces seguidas o rompe algo que funcionaba: revertir, anotarlo aquí y pasar a la siguiente.
> - Al final: resumen, capturas y **DETENERSE**.

## Paso 0 · Preparación
- [x] Rama `mejoras` creada desde `main` (`9b1f927`)
- [x] `scripts/reanudar.bat`: `claude -p --continue --permission-mode dontAsk` con lista de herramientas permitidas y `git push`/`aws` prohibidos
- [x] Tarea `ProyectaIA-reanudar` en el Programador de tareas, para el 29/11/2026 a las 04:40
- [x] [[ADR-008 Regla de validacion tras usar el test]]
- [x] Este archivo
- [ ] Commit del paso 0

## Mejora 1 · Horizonte corto plazo (1 y 3 meses)
- [ ] LightGBM cuantílico P10/P50/P90 para `target_ret_1m` y `target_ret_3m` (gap = horizonte, Optuna solo con walk-forward)
- [ ] Variables técnicas por instrumento, si hacen falta, para que el S&P y el Nasdaq no tengan la misma mediana
- [ ] Comparar contra el baseline de cada horizonte; test una sola vez
- [ ] API: parámetro de horizonte (`corto_1m`, `corto_3m`, `largo_12m`) en `POST /simulaciones`
- [ ] Simulador: selector de horizonte
- [ ] pytest, ruff, EXP, CRISP-DM, bitácora y commit

## Mejora 2 · Acciones individuales (MSFT, NVDA, WALMEX.MX)
- [ ] ETL: los 3 tickers (WALMEX en MXN, precios ajustados)
- [ ] Modelo: incluirlos (decidir con validación cómo: modelo propio o apilado)
- [ ] Simulador, Comparador y K-Means
- [ ] Sesgo de supervivencia documentado en el vault y como nota visible en la interfaz
- [ ] pytest, ruff, EXP, CRISP-DM, bitácora y commit

## Mejora 3 · Backtest de estrategia cuantitativa
- [ ] Predicciones fuera de muestra (walk-forward) de P10 a 1 o 3 meses
- [ ] Estrategia mensual: índice si P10 > umbral; si no, CETES. Umbral elegido solo con validación
- [ ] Comparar contra comprar y mantener y contra 100 % CETES: rendimiento anualizado, volatilidad, Sharpe, caída máxima y número de operaciones, con costo de 0.1 % por operación
- [ ] Página "Estrategia" en Streamlit con curva de capital y tabla de métricas
- [ ] pytest, ruff, EXP, CRISP-DM, bitácora y commit

## Cierre
- [ ] Resumen final con las métricas de cada mejora y lo pendiente
- [ ] Capturas actualizadas en `docs/capturas/`
- [ ] DETENERSE

## Bitácora de incidentes
_(fallos, reversiones y decisiones tomadas sin el usuario)_
