---
tags: [adr]
estado: aceptada
fecha: 2026-11-28
---
# ADR-004 · Asistente LLM sin RAG en la primera versión

## Contexto
La tecnología emergente cuenta 10 pts. Un RAG completo agrega riesgo con solo 4 días de trabajo.

## Decisión
- v1: el endpoint `/explicacion` envía al LLM (Claude, vía SDK `anthropic`) el resultado estructurado de la simulación y devuelve una explicación en lenguaje claro, con aviso de que no es asesoría financiera.
- v2 (si hay tiempo): RAG con pgvector sobre documentos públicos de educación financiera (CONDUSEF, Banxico).

## Consecuencias
- Se cumple el criterio con bajo riesgo. pgvector ya queda instalado en la imagen de Postgres para la v2.
- Requiere `ANTHROPIC_API_KEY` en `.env`. Si no hay llave, la API devuelve una explicación de plantilla para que la demo no falle.
