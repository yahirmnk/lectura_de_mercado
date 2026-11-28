---
tags: [adr]
estado: aceptada
fecha: 2026-11-28
---
# ADR-002 · Interfaz Streamlit con tema de terminal de trading

## Contexto
Se quería una web futurista estilo plataformas de trading. La rúbrica exige Streamlit: sin Streamlit, el criterio 7 vale 0 puntos.

## Decisión
- Streamlit con tema oscuro propio (`.streamlit/config.toml` + `app/styles/theme.css`).
- Gráficas Plotly con paleta neón; ticker animado con CSS; tarjetas KPI; tipografía monoespaciada para cifras.
- Inspiración en plataformas de trading, sin logos, nombres ni marcas de terceros.

## Consecuencias
- Se cumple la rúbrica y se obtiene el look buscado sin construir otro frontend.
- Componentes visuales centralizados en `app/components/` para reutilizarlos en todas las páginas.
