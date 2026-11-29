"""Punto de entrada de la API de ProyectaIA."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api.routers import (
    estrategia,
    explicacion,
    instrumentos,
    mercado,
    modelo,
    salud,
    simulaciones,
)
from api.schemas.comun import AVISO
from api.services.estado import cargar_estado
from core.config import Settings, get_settings

log = logging.getLogger(__name__)

DESCRIPCION = f"""
API de **ProyectaIA**: sistema de proyección probabilística de rendimientos en instrumentos
financieros (S&P 500, Nasdaq, ETFs y CETES 28) mediante machine learning.

El sistema no da una cifra exacta: proyecta **escenarios** (P10 / P50 / P90) y la
**probabilidad de pérdida** con un Monte Carlo alimentado por un modelo LightGBM de regresión
cuantílica, y los explica en lenguaje natural con un LLM.

**{AVISO}**
"""

TAGS = [
    {"name": "Sistema", "description": "Estado del servicio, del modelo y de la BD."},
    {"name": "Instrumentos", "description": "Catálogo con perfiles de riesgo (K-Means)."},
    {"name": "Simulaciones", "description": "Escenarios de Monte Carlo y su historial."},
    {"name": "Explicación (LLM)", "description": "Texto en lenguaje natural del resultado."},
    {"name": "Modelo", "description": "Métricas de evaluación del modelo vigente."},
    {"name": "Mercado", "description": "Indicadores de México, cierres e historia (Inicio)."},
    {
        "name": "Estrategia",
        "description": "Backtest histórico educativo de la señal P10 (índice o CETES) vs "
        "comprar y mantener; en test empata con comprar y mantener (ADR-008).",
    },
]


def sembrar_al_arrancar(settings: Settings) -> None:
    """Seed idempotente de la BD; si la BD no responde, solo se registra una advertencia."""
    if not settings.api_seed_on_startup:
        return
    try:
        from api.services.seed import sembrar
        from core.db import SessionLocal

        with SessionLocal() as db:
            log.info("Seed: %s", sembrar(db, settings))
    except Exception as exc:  # noqa: BLE001 - la API debe arrancar aunque la BD esté caída
        log.warning("No se pudo sembrar la BD al arrancar: %s", type(exc).__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Carga UNA vez el contexto de Monte Carlo, la metadata y el backtest; siembra la BD."""
    settings = get_settings()
    app.state.modelos = cargar_estado(settings)
    sembrar_al_arrancar(settings)
    yield


def crear_app() -> FastAPI:
    """Construye la aplicación con routers, CORS y documentación OpenAPI."""
    settings = get_settings()
    aplicacion = FastAPI(
        title="ProyectaIA API",
        summary=AVISO,
        description=DESCRIPCION,
        version="0.2.0",
        openapi_tags=TAGS,
        lifespan=lifespan,
    )
    aplicacion.add_middleware(
        CORSMiddleware,
        allow_origins=settings.api_cors_origins,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )
    for r in (salud, instrumentos, simulaciones, explicacion, modelo, mercado, estrategia):
        aplicacion.include_router(r.router)
    return aplicacion


app = crear_app()
