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
- [x] ✅ Entrenamiento real ejecutado por el usuario el 29 nov (`ml.train_corto` y `--produccion`). Antes: ⛔ **ENTRENAMIENTO REAL BLOQUEADO.** El clasificador de permisos rechazó dos veces `uv run python -m ml.train_corto` ("Destructive or Unwanted Actions"; probablemente por la llamada a `subir_a_s3`, aunque está desactivada). **No reintentarlo ni rodearlo: requiere aprobación del usuario.** Comandos para el usuario:
  - `uv run python -m ml.train_corto` → `models/corto-v1/` (validación y test una vez)
  - `uv run python -m ml.train_corto --produccion` → `models/corto-v1-prod/`
- [x] Comparación contra el baseline en test ([[EXP-009-corto-v1]]): 1m gana (0.0108 vs 0.0110), 3m pierde por poco (0.0189 vs 0.0186); cobertura baja (74.6 % y 70.7 %); P50 idéntica entre índices. Antes: Solo hay una validación de depuración con 2 trials, no concluyente: 1m ≈ 4 % mejor que el baseline; 3m ≈ empate.
- [x] API: `horizonte` en `POST /simulaciones` (503 si no hay modelos cortos), `GET /simulaciones/horizontes`, `/salud` con `horizontes_disponibles` y migración `b3d1e7c2a4f5` aplicada
- [x] Simulador, Comparador y Asistente: selector de horizonte. Los horizontes cortos aparecen como "próximamente" mientras no haya modelos, con una nota amable y sin errores. Pruebas de la app en verde (frontend-dev, sin commit todavía).
- [x] pytest (189) y ruff en verde; commit de API e interfaz
- [x] EXP-009 registrado; métricas en la página Modelo. Horizontes cortos habilitados en la interfaz (verificado).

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
- [x] Resumen final con las métricas de cada mejora y lo pendiente (abajo)
- [x] Capturas actualizadas en `docs/capturas/`: inicio, simulador, comparador, asistente (Gemini), **estrategia** (nueva) y modelo
- [x] DETENERSE (05:10). No iniciar trabajo adicional.

## Bitácora de incidentes
_(fallos, reversiones y decisiones tomadas sin el usuario)_

- **~01:40 a 04:30 · Límite de uso:** los agentes de API e interfaz de la Mejora 2 se cortaron por el límite de 5 h. Se retomaron a las 04:30 con su avance guardado. El sistema detuvo la API (:8000) y Streamlit (:8501) por falta de memoria; no se reiniciaron.
- **04:30 · Tarea programada DESHABILITADA** (`schtasks /Change /TN "ProyectaIA-reanudar" /DISABLE`). Esta sesión se reanudó sola a las 04:30, y si la tarea corría a las 04:40 habría abierto una segunda sesión con `--continue` sobre la misma conversación, con cambios simultáneos en los mismos archivos. No se borró. Para borrarla: `schtasks /Delete /TN "ProyectaIA-reanudar" /F`.

- **00:45 · Mejora 1:** el clasificador de permisos rechazó dos veces el entrenamiento real (`uv run python -m ml.train_corto`) del agente ml-engineer. No se reintentó ni se rodeó: queda para el usuario. El código se conserva en commit (no rompe nada: 153 pruebas en verde y el modelo de 12 m sin cambios) en lugar de revertirlo, porque lo que falló fue un permiso, no el código. Se sigue con las partes que no dependen de ese entrenamiento.

## Resumen final (29 nov, 05:10)
Rama `mejoras`, de `d54287a` a la última. **Sin push, sin tocar `main` y sin AWS.** `pytest`: 285 passed (antes 126). `ruff` limpio.

### Mejora 1 · Horizonte corto (1 y 3 meses): ✅ COMPLETA (29 nov, tras el entrenamiento del usuario; ver abajo)
_Estado original de la noche:_ ⚠️ PARCIAL
- **Hecho:**
  - Código de entrenamiento (`ml/train_corto.py`) y 11 variables técnicas sin look-ahead.
  - `simular(horizonte=...)`, con `largo_12m` idéntico al anterior.
  - API: `horizonte`, `GET /simulaciones/horizontes` y migración `b3d1e7c2a4f5`.
  - Selector de horizonte en el Simulador, el Comparador y el Asistente.
- **Sin métricas.** ⛔ El entrenamiento real fue **bloqueado dos veces por el clasificador de permisos** y no se reintentó. Validación preliminar con 2 trials (no concluyente): a 1m el modelo supera al baseline en ≈4 %; a 3m, ≈ empate.
- **Para el usuario:** `uv run python -m ml.train_corto` y `uv run python -m ml.train_corto --produccion` (unos 10 min). Después, reiniciar la API: la interfaz habilita sola los horizontes cortos.

### Mejora 2 · Acciones individuales: ✅
- **ETL:** MSFT, NVDA y WALMEX.MX (MXN; se descartan 49 días sin operación). Índices y ETFs sin cambios.
- **Modelo** ([[EXP-006-acciones-v1]], test único):
  - MSFT: el modelo **gana** (pinball 0.0494 contra 0.0527).
  - NVDA: se usa el baseline (0.1299).
  - WALMEX: el modelo **pierde** (0.0627 contra 0.0542; elección frágil en validación).
- **K-Means** ([[EXP-007-kmeans-con-acciones]]): k = 6 (Silueta 0.455, DB 0.699). ⚠️ Los índices pasan de "moderado" a "moderado-conservador" y NVDA queda como "agresivo". **Revisar antes de la exposición.**
- **Sesgo de supervivencia:** nota en el vault ([[Sesgo-de-supervivencia]]) y visible en el Simulador, el Comparador y el Asistente.

### Mejora 3 · Backtest de estrategia: ✅
- **Regla elegida en validación:** índice si P10 a 1m > −13 %; si no, CETES. Costo de 0.1 % → [[EXP-008-estrategia-v1]].
- **^GSPC en MXN, validación** (2004-12 a 2022-08): estrategia +11.3 % anual (Sharpe 0.46, caída máxima −28.5 %) contra comprar y mantener +10.5 % (0.40, −33.6 %). Ganó por un solo episodio (2008-2009).
- **Test** (2022-11 a 2025-10, una vez): **empata** con comprar y mantener (+17.6 %, Sharpe 0.53), porque la señal nunca se activó. CETES: +10.8 %.
- **Lectura:** el P10 sirve como filtro de estrés extremo, no como *market timing*.
- API `GET /estrategia/backtest` y página "Estrategia".

### Pendientes para el usuario
1. **Aprobar o ejecutar** el entrenamiento corto (ver Mejora 1) y registrar su EXP.
2. **Decidir el K-Means:** quedarse con k = 6 con acciones, o fijar k = 3 / ampliar el rango de k.
3. **Revisar y fusionar** la rama `mejoras` a `main` (y hacer push) cuando se apruebe.
4. **Tarea programada `ProyectaIA-reanudar`:** está deshabilitada; borrarla con `schtasks /Delete /TN "ProyectaIA-reanudar" /F`.

### Detalles menores detectados
- En el mapa riesgo-rendimiento del Comparador, NVDA (≈38 % de rendimiento, ≈52 % de volatilidad) queda recortado en el borde y su etiqueta no se lee.
- La `conclusion` de `/estrategia/backtest` trae las cifras en MXN aunque se pida USD (la lectura de la página sí usa USD).
- `uv run alembic current` se queda colgado, aunque la BD y `alembic upgrade` funcionan; revisar `migrations/env.py`.
- Aviso "Page not found" al abrir páginas de Streamlit por URL directa (pendiente desde el 28 nov).
- La API y Streamlit quedaron **detenidos** (el sistema se quedó con poca memoria durante la noche). La BD en Docker sigue arriba.

## Cierre de pendientes (29 nov, sesión con el usuario)
- **Mejora 1 completa:** [[EXP-009-corto-v1]]. 1m gana, 3m pierde por poco, cobertura baja en test y P50 idéntica entre índices; todo reportado sin recalibrar. Horizontes cortos habilitados en el Simulador y el Comparador.
- **K-Means:** k = 3 fijo, centroides sin acciones → [[ADR-009 K-Means con acciones k=3 por interpretabilidad]]. Con acciones en el ajuste, k = 3 dejaba los índices como "conservador" (igual que CETES); el usuario eligió ajustar sin acciones.
- **WALMEX.MX:** se mantiene la elección de validación; se reporta que pierde en test.
- **Detalles menores corregidos:** etiqueta de NVDA en el mapa (margen y `cliponaxis`), conclusión de `/estrategia/backtest` en la moneda pedida, `alembic current` (causa: `localhost` → `::1` en Windows; ahora `127.0.0.1` y `connect_timeout`), y "Page not found" (carpeta `app/pages` → `app/paginas` y alias oculto `/inicio`).
- Capturas actualizadas, incluida `simulador_corto.png`.
