---
tags: [contexto, plan]
actualizado: 2026-12-07
---
# Plan de trabajo (exposición: miércoles 2 de diciembre)

Regla: primero que todo funcione de punta a punta, después pulir.

> **Avance al 28 nov:** el sábado se adelantó todo lo de los bloques de datos, modelo, API e interfaz, que funcionan de punta a punta en local. Ver [[2026-11-28]].

## Sábado 28 nov · Hecho (datos, modelo, API e interfaz)
### Base y datos
- [x] Repositorio en GitHub con este kit
- [x] `uv sync` y `docker compose up db` funcionando en local (puerto 5433)
- [x] ETL: yfinance (^GSPC, ^IXIC, SPY, QQQ, VOO, ^VIX)
- [x] ETL: Banxico SIE (CETES 28, tasa objetivo, tipo de cambio, INPC)
- [x] ETL: FRED (Fed Funds, Treasury 10Y)
- [x] Limpieza, variables y carga a `raw/` y `processed/` (en local; la carga a S3 está lista pero desactivada)

### Modelo
- [x] Baseline (cuantiles históricos)
- [x] LightGBM cuantílico P10/P50/P90 con walk-forward
- [x] Optuna
- [x] Métricas: RMSE, R², pinball y cobertura (v1 evaluada; no le gana al baseline en pinball media, ver [[5-Evaluacion]])
- [x] K-Means de instrumentos (Codo, Silueta, Davies-Bouldin) con k = 3
- [x] Monte Carlo para el monto y plazo del usuario
- [x] Modelos `.joblib` en local: `models/v1/` (evaluado) y `models/v2/` (producción)

### API e interfaz
- [x] Modelos SQLAlchemy y migración Alembic
- [x] Endpoints: /salud, /instrumentos, /simulaciones, /explicacion, /modelo/metricas y /mercado/resumen
- [x] Streamlit: Inicio, Simulador, Comparador, Asistente IA y Modelo
- [x] Tema futurista aplicado en todas las páginas
- [x] Asistente LLM funcionando (Gemini, con respaldo y plantilla)

## Domingo 29 nov · Despliegue (S3 + EC2 en Learner Lab) · Terminado el 7 dic, ver [[2026-12-07]]
- [x] Iniciar el Lab y copiar las credenciales temporales a `~/.aws/credentials`
- [x] Bucket S3 en `us-east-1`. Activar `s3_upload_enabled` y subir `raw/`, `processed/` y `models/v1` + `models/v2`
- [x] Docker: montar `models/` y `data/processed/` en el contenedor de la API (o leerlos desde S3) y correr `alembic upgrade head` al arrancar
- [x] Probar `docker compose up -d --build` completo en local (db + api + app)
- [x] EC2 Ubuntu con `LabInstanceProfile`, Security Groups (22, 8000, 8501) y Elastic IP
- [x] `.env` en EC2 (sin llaves de AWS; con `GEMINI_API_KEY`) y `restart: always`
- [x] URL pública operativa: probar /docs y las 5 páginas desde otra red
- [ ] Revisión del bloque con `rubric-reviewer`

## Lunes 30 nov · Pulido y documentación
- [ ] Corregir el aviso "Page not found" al abrir páginas de Streamlit por URL directa
- [ ] Mensaje de espera más claro en el Asistente (Gemini tarda 13-19 s)
- [ ] README, diagrama de arquitectura y manual técnico
- [ ] Reporte ejecutivo y métricas SEAES (simulaciones realizadas, instrumentos comparados)
- [ ] Revisión completa con `rubric-reviewer`

## Martes 1 dic · Ensayo
- [ ] Video de respaldo de la demo
- [ ] Ensayo con reparto de partes por integrante
- [ ] Verificar la URL pública el mismo día (sesión del Lab activa)

## Después de la exposición (si aplica)
- [ ] Documento final (introducción, problema con datos de Puebla, objetivos, CRISP-DM)
