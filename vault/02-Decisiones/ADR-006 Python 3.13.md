---
tags: [adr]
estado: aceptada
fecha: 2026-11-28
---
# ADR-006 · Python 3.13 en lugar de 3.12

## Contexto
El stack original fijaba Python 3.12. Pero el entorno local (`uv`, instalado vía pip) quedó con **Python 3.13.3**, y con esa versión se corrieron el ETL y el entrenamiento: los modelos `.joblib` de `v1` y `v2` se serializaron en 3.13. El Dockerfile usaba `python:3.12-slim`. Esa diferencia de versiones entre local y servidor puede romper la carga de artefactos (pickle/joblib, versiones de numpy, lightgbm y scikit-learn) en EC2.

## Decisión
- Python **3.13** en todo el proyecto: `Dockerfile` con `python:3.13-slim`, `requires-python = ">=3.13"`, `ruff target-version = "py313"` y `uv.lock` regenerado.
- CLAUDE.md queda actualizado.

## Consecuencias
- Se usa el mismo intérprete en local y en Docker/EC2, así que los modelos se cargan sin incompatibilidades.
- Cumple la rúbrica, que pide Python 3.10 o superior.
- Todas las dependencias del stack tienen ruedas para 3.13. Si alguna fallara en la imagen, se revisa aquí.
