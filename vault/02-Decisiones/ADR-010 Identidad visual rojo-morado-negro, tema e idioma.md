---
tags: [adr]
estado: propuesta
fecha: 2026-11-29
---
# ADR-010 · Identidad visual rojo-morado-negro, modo claro/oscuro e idioma ES/EN

Complementa [[ADR-002 Interfaz Streamlit con tema de terminal de trading]] (se conserva la estética de terminal de trading). Rama `estetica`; queda **propuesta** hasta que el usuario revise las capturas y se fusione.

## Contexto
Para la exposición se busca una interfaz lo más profesional posible, con identidad propia, legible para el jurado en proyector (modo claro) y accesible para un público no hispanohablante (inglés). La interfaz anterior usaba emojis y un solo tema oscuro.

## Decisión
**Paleta** (`app/components/theme.py`, variables `--pa-*` en `app/styles/theme.css`):

| Rol | Oscuro | Claro |
|---|---|---|
| fondo | #0A0A0F (negro) | #F5F4FA |
| panel | #13121B | #FFFFFF |
| texto | #ECEAF4 | #16141F |
| primario morado (botones) | #7C3AED | #6D28D9 |
| acento morado (texto) | #A78BFA | #6D28D9 |
| sube (verde, ▲) | #2EE59D | #047852 |
| baja (coral, ▼) | #FF6B5E | #C42B1C |
| marca carmesí | #E0245E | #B0124B |

- **Morado** = color primario. **Carmesí** (tono ~340°) solo para identidad: logotipo PROYECTA·IA en degradado carmesí→morado y una línea de marca; **nunca para datos**. El rojo de pérdida es coral (tono ~5°), distinto del de marca.
- Ganancia/pérdida siempre con ▲▼ además del color (no depende solo del color).
- **Contraste WCAG AA** verificado por prueba (`tests/app/test_tema.py`): texto ≥ 4.5:1 en ambos modos (texto 16.6; sube/baja ≥ 5.0); logotipo (texto grande en negritas) ≥ 3:1 (4.3 oscuro, 6.3 claro).

**Modo claro/oscuro:** Streamlit 1.67 admite `[theme.light]`/`[theme.dark]` en `config.toml`, pero no permite cambiarlos desde Python. Se usa un interruptor en la barra lateral → `st.session_state["tema"]` + query param `?tema=` (persiste entre páginas y al recargar); se inyectan variables CSS y Plotly toma la paleta activa. Oscuro por defecto.

**Idioma:** selector ES/EN → `st.session_state["idioma"]` + `?idioma=`; textos en `app/i18n.py` con `t(clave)`; `POST /explicacion` recibe `idioma` (Gemini y la plantilla responden en ese idioma, con el aviso legal traducido). Fechas y números con formato propio por idioma (sin depender del locale del sistema).

**Íconos:** sin emojis (prueba por regex); Material Symbols monocromos solo donde aportan.

## Consecuencias
- (+) Identidad propia sin marcas de terceros; legible en proyector; demo bilingüe.
- (−) Algunos selectores CSS dependen de la estructura interna de Streamlit 1.67; la tabla (`st.dataframe`, canvas) se adapta al modo claro con un filtro de inversión.
- (−) Textos generados por la API (conclusiones de métricas y backtest, supuestos, errores) siguen en español; en inglés se marcan como "service-generated text, in Spanish".
