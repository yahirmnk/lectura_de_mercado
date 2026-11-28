---
tags: [contexto, rubrica]
---
# Rúbrica (resumen) — 100 pts

Escala: **AU** 95-100 · **DE** 85-94 · **SA** 75-84 · **NA** < 75.
Niveles por criterio: Excelente 100% · Destacado 80% · Suficiente 60% · No acreditado 0-40%.

## Bloque I · Pertinencia territorial, SEAES y tecnología emergente (20)
| # | Criterio | Pts | Para Excelente |
|---|---|---|---|
| 1 | Problemática regional/estatal + SEAES | 10 | Datos oficiales verificables de Puebla; criterio SEAES integrado de forma **explícita y medible** |
| 2 | Tecnología emergente y gobernanza ética | 10 | LLM/RAG, AutoML, MLOps, etc. con valor agregado; normatividad, privacidad y mitigación de sesgos |

## Bloque II · Datos, Data Warehouse y modelo ML (35)
| # | Criterio | Pts | Para Excelente |
|---|---|---|---|
| 3 | Metodología, ETL y DW (S3/Drive) | 12 | CRISP-DM/KDD; ETL en Python con nulos, outliers e ingeniería de atributos; train/test; DW funcional en S3 |
| 4 | Implementación del modelo | 13 | Modelo justificado, con arquitectura y supuestos matemáticos documentados |
| 5 | Evaluación, métricas y optimización | 10 | RMSE, R² (supervisado) / Silueta, Codo, Davies-Bouldin (no supervisado); **validación cruzada y ajuste de hiperparámetros** |

## Bloque III · Arquitectura, stack Python y AWS EC2 (30)
| # | Criterio | Pts | Para Excelente |
|---|---|---|---|
| 6 | Backend API y persistencia | 12 | FastAPI modular, Swagger/OpenAPI, Pydantic, SQLAlchemy ORM a PostgreSQL |
| 7 | Interfaz Streamlit y storytelling | 8 | Streamlit conectado a la API, visualizaciones efectivas, **filtros dinámicos** y narrativa para tomadores de decisiones. ⚠️ Sin Streamlit = 0 |
| 8 | Despliegue en AWS EC2 | 10 | FastAPI + Streamlit + PostgreSQL + S3 en EC2, servicios gestionados, Security Groups, variables de entorno, **URL pública operativa** |

## Bloque IV · Repositorio, documentación y sustentación (15)
| # | Criterio | Pts | Para Excelente |
|---|---|---|---|
| 9 | Repositorio y documentación | 8 | Código limpio, README, requirements/Docker, `.env.example`, diagrama de arquitectura, manual técnico, reporte ejecutivo |
| 10 | Sustentación oral y demo en vivo | 7 | Dominio técnico, demo en EC2 en tiempo real, **participación equitativa del equipo** |

## Requisitos técnicos obligatorios
- [ ] Python 3.10+ en ETL, entrenamiento e inferencia
- [ ] DW en S3 (boto3) para crudos, procesados y artefactos
- [ ] PostgreSQL + SQLAlchemy para bitácoras, metadatos, usuarios, predicciones
- [ ] FastAPI + Uvicorn, `/docs`, Pydantic, modelo `.joblib` cargado eficientemente
- [ ] Streamlit conectado a FastAPI/PostgreSQL con storytelling
- [ ] EC2 Ubuntu, Security Groups (8000/8501), systemd/Docker, `.env` protegido

## SEAES
Criterio rector declarado en la introducción del reporte: **Innovación social** — herramienta gratuita y replicable por cajas de ahorro, cooperativas o programas de educación financiera en Puebla.
Métricas propuestas: simulaciones realizadas, instrumentos comparados por usuario, porcentaje de usuarios que comparan contra la inflación.
