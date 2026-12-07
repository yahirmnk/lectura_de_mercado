---
tags: [adr]
estado: aceptada
fecha: 2026-12-05
---
# ADR-012 · Página de presentación tipo firma de asesoría

## Contexto
Se quería una entrada al sistema con presentación profesional, como la de una firma de planeación financiera, desde la cual el usuario abra el simulador.

## Decisión
- Página estática `web/index.html` (HTML + CSS + JS mínimo, sin frameworks) servida por un contenedor `nginx` en el puerto 80 de la misma EC2.
- Los botones calculan la URL del simulador con el mismo host (`:8501/simulador`, `?ui=basic` para el modo sencillo) . Sin enlace a la API en la página.
- Paleta: rojo, azul y morado sobre fondos claros (versión 2, ver abajo). Elemento distintivo: el abanico de escenarios en la portada.
- Contenido honesto: sin testimonios ni cifras de clientes inventadas; las cifras mostradas salen del propio sistema (inflación vs CETES). Aviso de que es un proyecto escolar universitario (sin nombrar la universidad ni la materia), no una entidad registrada ante la CNBV, y no asesoría financiera.

## Consecuencias
- Requiere abrir el puerto 80 en el security group.
- No toca la API, los modelos ni Streamlit.

## Versiones de color (2026-12-05)
- **Versión 1** (`web/index.html`, ruta `/`): hueso, café con leche, azul, vino y rojo.
- **Versión 2** (`web/v2/index.html`, ruta `/v2/`): rojo, azul y morado sobre fondos claros (blanco lavanda).
Misma estructura y contenido; solo cambia la paleta. Se elegirá una para la exposición.
- **Versión 3** (`web/v3/index.html`, ruta `/v3/`): institucional. Portada en azul marino, fondos blancos y gris azulado, rojo de acento, morado discreto en el llamado final y titulares en serif (Source Serif 4), con aire de banca privada.

**Elegida: versión 2** (rojo, azul y morado). Queda como `web/index.html` en la ruta `/`; las versiones 1 y 3 se retiraron (siguen en el historial de Git).
