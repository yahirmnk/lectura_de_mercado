---
tags: [adr]
estado: aceptada
fecha: 2026-11-28
---
# ADR-007 · `/mercado/resumen` lee las series procesadas desde la API

## Contexto
La página de Inicio necesita datos reales: inflación, CETES 28, tasa real, tipo de cambio, cotizaciones e historia mensual. Ninguno de los endpoints existentes los exponía. Por regla, Streamlit no debe leer los archivos de datos directamente.

## Decisión
- Nuevo endpoint `GET /mercado/resumen?desde=AAAA`, con el tag "Mercado". Lee `data/processed/series/*.parquet` generados por el ETL, con una caché que se invalida cuando cambian los archivos.
- Responde 503 si no hay series y 422 si `desde` es anterior a 1985.
- La interfaz consume solo la API.

## Consecuencias
- Se mantiene la separación entre la interfaz y los datos, que es lo que pide la rúbrica: Streamlit conectado a la API.
- En Docker y EC2 hay que montar `data/processed/` en el contenedor de la API (igual que `models/`), o más adelante leer desde `s3://<bucket>/processed/`.
- Los datos solo se actualizan cuando se vuelve a correr el ETL.
