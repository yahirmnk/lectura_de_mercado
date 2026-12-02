---
tags: [adr]
estado: aceptada
fecha: 2026-12-01
---
# ADR-011 · Modo básico para usuarios sin experiencia

## Contexto
La interfaz profesional (filtros, horizontes, métricas, SHAP, backtest) es ideal para el jurado, pero abruma a quien nunca ha invertido, que es el público del problema social del proyecto.

## Decisión
- Un estado global `uiMode` (`"pro"` | `"basic"`) en `st.session_state`, con un interruptor «Modo básico» en la barra lateral, igual que el de modo oscuro. Persiste entre páginas y en la URL (`?ui=basic`). Streamlit no puede leer `localStorage`, por eso se usa el mismo mecanismo que el idioma y el tema.
- Mismas páginas, mismos datos y mismas llamadas a la API: solo cambia qué se muestra (`es_basico()` en `app/components/pagina.py`). Backend, modelos y BD sin cambios.
- En Modo básico: menú de 4 páginas (sin Estrategia ni Modelo), sin filtros avanzados, sin selector de horizonte (solo años), sin tablas técnicas ni K-Means; etiquetas cotidianas («Si te va mal», «Lo más probable», «Si te va bien»), ayudas paso a paso, botones grandes y un resumen «En pocas palabras».
- Botón «Modo profesional» siempre visible arriba del contenido para volver con un clic.

## Consecuencias
- Refuerza el criterio SEAES de Innovación social: la herramienta es usable por cualquier persona.
- El aviso legal y las notas de moneda y sesgo de supervivencia se mantienen en ambos modos.
- Pruebas en `tests/app/test_paginas.py` (modo básico, interruptor, persistencia, inglés y regreso a profesional).
