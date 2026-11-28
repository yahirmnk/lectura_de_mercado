---
name: checklist-rubrica
description: Revisión rápida de los requisitos técnicos obligatorios de la rúbrica UTBIS (Python, S3, PostgreSQL+SQLAlchemy, FastAPI, Streamlit, EC2, repositorio). Usar cuando el usuario pregunte "¿qué nos falta?", "¿cumplimos la rúbrica?" o antes de la exposición. Para una evaluación profunda, delegar al agente rubric-reviewer.
---

# Checklist rápido de la rúbrica

Verifica cada punto en el repositorio (no supongas) y responde con ✅ / ⚠️ / ❌ y la evidencia:

**Requisitos técnicos obligatorios**
- [ ] ETL, entrenamiento e inferencia 100% en Python 3.10+ (`etl/`, `ml/`)
- [ ] Data Warehouse en S3 vía `boto3` con `raw/`, `processed/`, `models/` (`core/s3.py`)
- [ ] Modelos SQLAlchemy para bitácoras, usuarios y predicciones (`api/models/`)
- [ ] FastAPI + Uvicorn con `/docs`, esquemas Pydantic y modelo `.joblib` cargado una sola vez
- [ ] Streamlit conectado a FastAPI con visualizaciones dinámicas y storytelling
- [ ] EC2 Ubuntu activa, Security Groups 8000/8501, Docker/systemd, `.env` protegido

**Modelo y evaluación**
- [ ] Metodología CRISP-DM documentada (`vault/03-CRISP-DM/`)
- [ ] Partición train/test temporal + validación cruzada walk-forward
- [ ] Ajuste de hiperparámetros (Optuna) documentado
- [ ] RMSE y R²; Codo, Silueta y Davies-Bouldin

**Bloque I**
- [ ] Problemática de Puebla con datos oficiales en la introducción
- [ ] Criterio SEAES (Innovación social) con métricas medibles
- [ ] Tecnología emergente funcional (asistente LLM) + aviso legal, privacidad y sesgos

**Repositorio**
- [ ] README, `pyproject.toml`/`requirements.txt`, Dockerfile, `.env.example`, diagrama de arquitectura, manual técnico, reporte ejecutivo

Al final: lista de los ❌ ordenados por puntos en juego.
