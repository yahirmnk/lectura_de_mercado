---
tags: [arquitectura]
---
# Arquitectura

```mermaid
flowchart TD
    A[Yahoo Finance] --> E[ETL Python]
    B[Banxico SIE] --> E
    C[FRED] --> E
    E -->|raw / processed| S3[(AWS S3<br/>Data Warehouse)]
    S3 --> T[Entrenamiento ML<br/>LightGBM cuantílico + K-Means]
    T -->|models/*.joblib| S3
    subgraph EC2 [AWS EC2 · Docker Compose]
        API[FastAPI + Pydantic<br/>:8000]
        DB[(PostgreSQL + pgvector)]
        UI[Streamlit<br/>:8501]
        API <-->|SQLAlchemy| DB
        UI -->|HTTP| API
    end
    S3 -->|carga modelo al iniciar| API
    API -->|explicación| LLM[LLM · Claude API]
    U((Usuario)) --> UI
```

## Componentes
| Componente | Tecnología | Puerto |
|---|---|---|
| ETL | Python, pandas, yfinance, requests | — |
| Data Warehouse | AWS S3 (boto3) | — |
| Entrenamiento | scikit-learn, LightGBM, Optuna, SHAP | — |
| API | FastAPI, Uvicorn, Pydantic, SQLAlchemy | 8000 |
| BD | PostgreSQL 16 + pgvector | 5432 (interno) |
| Interfaz | Streamlit, Plotly | 8501 |
| LLM | Anthropic SDK | — |
