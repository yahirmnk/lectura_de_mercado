---
tags: [contexto, plan]
---
# Plan de trabajo (exposición: miércoles 2 de diciembre)

Regla: primero que todo funcione de punta a punta, después pulir.

## Sábado 28 nov · Base y datos
- [x] Repositorio en GitHub con este kit
- [x] `uv sync` y `docker compose up db` funcionando en local (puerto 5433)
- [ ] Bucket S3 creado en Learner Lab
- [x] ETL: yfinance (^GSPC, ^IXIC, SPY, QQQ, VOO, ^VIX)
- [x] ETL: Banxico SIE (CETES 28, tasa objetivo, tipo de cambio, INPC)
- [x] ETL: FRED (Fed Funds, Treasury 10Y)
- [x] Limpieza + variables + carga a `raw/` y `processed/` (local; S3 desactivado)

## Domingo 29 nov · Modelo
- [x] Baseline (cuantiles históricos)
- [x] LightGBM cuantílico P10/P50/P90 con walk-forward
- [x] Optuna
- [x] Métricas: RMSE, R², pinball, cobertura
- [x] K-Means de instrumentos (Codo, Silueta, Davies-Bouldin)
- [x] Monte Carlo para el monto y plazo del usuario
- [ ] Modelos `.joblib` en `s3://.../models/` (local en `models/v1/` ✔; falta S3)

## Lunes 30 nov · API e interfaz
- [x] Modelos SQLAlchemy + migración Alembic
- [x] Endpoints: /salud, /instrumentos, /simulaciones, /explicacion, /modelo/metricas
- [x] Streamlit: Inicio, Simulador, Comparador, Asistente IA, Modelo
- [x] Tema futurista aplicado en todas las páginas

## Martes 1 dic · Nube y ensayo
- [x] Asistente LLM funcionando (Gemini, con plantilla de respaldo)
- [ ] Despliegue en EC2 con Elastic IP
- [ ] README, diagrama, manual técnico
- [ ] Revisión con `rubric-reviewer`
- [ ] Video de respaldo de la demo
- [ ] Ensayo con reparto de partes por integrante

## Después de la exposición (si aplica)
- [ ] Documento final (introducción, problema con datos de Puebla, objetivos, CRISP-DM)
