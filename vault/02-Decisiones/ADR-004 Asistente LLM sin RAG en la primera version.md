---
tags: [adr]
estado: aceptada (actualizada 2026-11-28: proveedor Gemini)
fecha: 2026-11-28
---
# ADR-004 · Asistente LLM sin RAG en la primera versión

## Contexto
La tecnología emergente cuenta 10 pts. Un RAG completo agrega riesgo con solo 4 días de trabajo.

## Decisión
- v1: el endpoint `/explicacion` envía al LLM el resultado estructurado de la simulación y devuelve una explicación en lenguaje claro, con el aviso de que no es asesoría financiera.
- v2 (si hay tiempo): RAG con pgvector sobre documentos públicos de educación financiera (CONDUSEF, Banxico).

## Actualización 2026-11-28 · Cambio de proveedor a Gemini
- **Qué cambió:** el proveedor pasa de Claude (SDK `anthropic`) a **Gemini**, con el SDK oficial `google-genai` (`>=3.6.1`). Se quitó la dependencia `anthropic`.
- **Por qué:** el equipo ya tiene `GEMINI_API_KEY` y el nivel gratuito de Gemini permite hacer la demo sin costo.
- **Modelo:** `gemini-3.8-flash`, el Flash **estable** del nivel gratuito según la documentación oficial (página de modelos y precios de Google AI Studio, consultada el 2026-11-28). Se fija la versión en lugar de usar el alias `gemini-flash-latest`, como recomienda Google para producción. Se puede cambiar con `GEMINI_MODEL`.
- **Configuración:** `GEMINI_API_KEY`, `GEMINI_MODEL` y `GEMINI_MODELOS_RESPALDO` en `core/config.py` y `.env.example`. Timeout de 12 s por modelo, sin reintentos, razonamiento bajo (`thinking_level=LOW`) y hasta 2048 tokens de salida.
- **Modelo de respaldo:** en la prueba real del 2026-11-28, `gemini-3.8-flash` respondió de forma intermitente con 503 (alta demanda), 504 (tiempo agotado) y 403 con la llave del nivel gratuito. Además, no acepta `thinking_level=MINIMAL` (400). Por eso, si falla el principal se intenta `gemini-3.6-flash` (Flash estable anterior), y solo después la plantilla. La explicación real de la demo la generó `gemini-3.6-flash`.
- **Respuestas truncadas:** si Gemini corta la respuesta por el límite de tokens (`MAX_TOKENS`), se trata como fallo. Con 1024 tokens pasaba, porque el razonamiento consume parte del límite.
- **Tolerancia a fallos:** si no hay llave, o todos los modelos de Gemini fallan (límite de cuota, red, error, respuesta vacía o truncada), la API devuelve la **explicación de plantilla** con los mismos números. La API nunca se rompe por el LLM.
- **Interfaz:** la página del Asistente muestra "Generado con IA (Gemini)" o "Explicación automática (plantilla)", según el campo `fuente`.

## Privacidad (nivel gratuito)
- Según los términos de la Gemini API (sección *Unpaid Services*), en el nivel gratuito Google **usa las entradas y salidas para mejorar sus productos**, y **pueden ser leídas por revisores humanos**. Google pide no enviar información sensible, confidencial o personal.
- **Mitigación:**
  - Al LLM solo se envía una lista blanca de campos numéricos de la simulación (`datos_para_llm`): instrumento, monto, plazo, P10/P50/P90, probabilidad de pérdida, rendimientos, nota de moneda y versión del modelo.
  - **Nunca** se envían el id de la simulación, el id de usuario ni el alias.
  - Hay una prueba automática que lo verifica.
- Cumple la LFPDPPP porque no se recaban datos personales. Si el proyecto se usara en producción real, convendría pasar al nivel de pago, donde Google no usa los datos para mejorar sus productos.

## Consecuencias
- Se cumple el criterio con bajo riesgo. pgvector ya queda instalado en la imagen de Postgres para la v2.
- La demo funciona aunque se agote la cuota gratuita, porque la plantilla sirve de respaldo.
- El stack de CLAUDE.md queda actualizado: LLM con el SDK `google-genai`.
