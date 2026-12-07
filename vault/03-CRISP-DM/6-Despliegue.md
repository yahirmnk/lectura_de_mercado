---
tags: [crisp-dm]
fase: 6
---
# 6 · Despliegue

Ver [[Arquitectura]] y [[Despliegue]]. Desplegado el 2026-12-07 ([[2026-12-07]]).

- Página de presentación: http://100.63.236.173/
- URL pública Streamlit: http://100.63.236.173:8501/
- URL API (/docs): http://100.63.236.173:8000/docs
- Estado de la API (/salud): http://100.63.236.173:8000/salud (modelo v2 cargado, BD conectada)
- Repositorio: https://github.com/yahirmnk/lectura_de_mercado
- Infraestructura: EC2 t3.medium (Ubuntu 24.04) con `LabInstanceProfile`, Elastic IP `100.63.236.173`, Docker Compose con 4 servicios (db, api, app, web) y `restart: always`.
- Data Warehouse: S3 `proyectaia-yahir-dw-2026` (`raw/`, `processed/`, `models/`), 105 archivos.
- Monitoreo / bitácora de predicciones: tabla `simulaciones` en PostgreSQL.
