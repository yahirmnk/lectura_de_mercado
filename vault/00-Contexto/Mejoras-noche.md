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
- [x] Commit del paso 0

## Mejora 1 · Horizonte corto plazo (1 y 3 meses)
- [x] Código: `ml/train_corto.py` con walk-forward (gap = h), Optuna y conjuntos M/T/TI/TC elegidos solo por validación. El test se evalúa una sola vez al final.
- [x] 11 variables técnicas en el ETL (`ret_1w`, `ret_2w`, `rsi_14`, `dist_sma20`, `vol_1w`, `ratio_vol_1m_12m`, `z_ret_1m`, `corr_63d`, `beta_63d`, `ret_rel_1m`, `ret_rel_3m`) e interacciones `ixic_x_*`, sin look-ahead y con pruebas. `data/processed` regenerado.
- [x] `simular(..., horizonte=...)` admite `largo_12m`, `corto_3m` y `corto_1m`. Con `largo_12m` la salida es idéntica a la de antes (verificado con una prueba).
- [ ] ⛔ **ENTRENAMIENTO REAL BLOQUEADO.** El clasificador de permisos rechazó dos veces `uv run python -m ml.train_corto` ("Destructive or Unwanted Actions"; probablemente por la llamada a `subir_a_s3`, aunque está desactivada). **No reintentarlo ni rodearlo: requiere aprobación del usuario.** Comandos para el usuario:
  - `uv run python -m ml.train_corto` → `models/corto-v1/` (validación y test una vez)
  - `uv run python -m ml.train_corto --produccion` → `models/corto-v1-prod/`
- [ ] Comparación contra el baseline en test: pendiente del entrenamiento. Solo hay una validación de depuración con 2 trials, no concluyente: 1m ≈ 4 % mejor que el baseline; 3m ≈ empate.
- [x] API: `horizonte` en `POST /simulaciones` (503 si no hay modelos cortos), `GET /simulaciones/horizontes`, `/salud` con `horizontes_disponibles` y migración `b3d1e7c2a4f5` aplicada
- [x] Simulador, Comparador y Asistente: selector de horizonte. Los horizontes cortos aparecen como "próximamente" mientras no haya modelos, con una nota amable y sin errores. Pruebas de la app en verde (frontend-dev, sin commit todavía).
- [x] pytest (189) y ruff en verde; commit de API e interfaz
- [ ] EXP: pendiente de métricas reales

## Mejora 2 · Acciones individuales (MSFT, NVDA, WALMEX.MX)
- [x] ETL: MSFT, NVDA y WALMEX.MX (MXN) con las 49 columnas de features y targets. Se descartan 49 días sin operación de WALMEX. Índices y ETFs byte-idénticos. 198 pruebas en verde.
- [x] Modelo: [[EXP-006-acciones-v1]]. Elegido por validación: MSFT modelo, NVDA baseline, WALMEX modelo. Test único: MSFT gana, WALMEX pierde. K-Means con k = 6 ([[EXP-007-kmeans-con-acciones]]): cambian las etiquetas, ⚠️ revisar.
- [x] API (catálogo con 9 instrumentos, `nota_sesgo`, 503 para acciones con horizonte corto, métricas `acciones` y `kmeans_acciones`) e interfaz (Simulador, Comparador, Modelo, Asistente; WALMEX en MXN; 6 perfiles con color y forma). Integración verificada con datos reales.
- [x] Sesgo de supervivencia: nota en el vault ✔ ([[Sesgo-de-supervivencia]]); nota visible en el Simulador, el Comparador y el Asistente ✔
- [x] pytest (249) y ruff en verde, EXP-006 y EXP-007, CRISP-DM, bitácora y commit

## Mejora 3 · Backtest de estrategia cuantitativa
- [x] Predicciones fuera de muestra de P10 (walk-forward expansivo, reentrenamiento cada 12 meses, 0 violaciones de look-ahead) → [[EXP-008-estrategia-v1]]
- [x] Estrategia mensual: elegidos por validación 1m y P10 > −13 % (^GSPC)
- [x] Comparar contra comprar y mantener y contra 100 % CETES: rendimiento anualizado, volatilidad, Sharpe, caída máxima y número de operaciones, con costo de 0.1 % por operación. Test: **empata** con comprar y mantener (+17.6 % anual en MXN); CETES +10.8 %
- [x] `GET /estrategia/backtest` (moneda MXN/USD, ticker) y página "Estrategia" (en "Para el jurado"): curva de capital con meses en CETES, tabla con ▲▼, rejilla de validación y lectura honesta generada desde los números
- [x] pytest (285) y ruff en verde, EXP-008, CRISP-DM, bitácora y commit

## Cierre
- [ ] Resumen final con las métricas de cada mejora y lo pendiente
- [ ] Capturas actualizadas en `docs/capturas/`
- [ ] DETENERSE

## Bitácora de incidentes
_(fallos, reversiones y decisiones tomadas sin el usuario)_

- **~01:40 a 04:30 · Límite de uso:** los agentes de API e interfaz de la Mejora 2 se cortaron por el límite de 5 h. Se retomaron a las 04:30 con su avance guardado. El sistema detuvo la API (:8000) y Streamlit (:8501) por falta de memoria; no se reiniciaron.
- **04:30 · Tarea programada DESHABILITADA** (`schtasks /Change /TN "ProyectaIA-reanudar" /DISABLE`). Esta sesión se reanudó sola a las 04:30, y si la tarea corría a las 04:40 habría abierto una segunda sesión con `--continue` sobre la misma conversación, con cambios simultáneos en los mismos archivos. No se borró. Para borrarla: `schtasks /Delete /TN "ProyectaIA-reanudar" /F`.

- **00:45 · Mejora 1:** el clasificador de permisos rechazó dos veces el entrenamiento real (`uv run python -m ml.train_corto`) del agente ml-engineer. No se reintentó ni se rodeó: queda para el usuario. El código se conserva en commit (no rompe nada: 153 pruebas en verde y el modelo de 12 m sin cambios) en lugar de revertirlo, porque lo que falló fue un permiso, no el código. Se sigue con las partes que no dependen de ese entrenamiento.
