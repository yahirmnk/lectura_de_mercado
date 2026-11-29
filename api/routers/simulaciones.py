"""Router de simulaciones de Monte Carlo."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from api.deps import requerir_contexto
from api.models import Simulacion
from api.schemas.simulaciones import SimulacionIn, SimulacionOut
from api.services.instrumentos import buscar_instrumento
from api.services.simulaciones import (
    ErrorSimulacion,
    a_respuesta,
    crear_simulacion,
    resolver_usuario,
)
from core.config import Settings, get_settings
from core.db import get_db
from ml.montecarlo import ContextoMC

router = APIRouter(prefix="/simulaciones", tags=["Simulaciones"])

ERROR_BD = "La base de datos no está disponible; intente más tarde."


@router.post(
    "",
    response_model=SimulacionOut,
    status_code=status.HTTP_201_CREATED,
    summary="Simular escenarios de inversión",
    description=(
        "Proyecta el valor final de `monto` invertido `plazo_anios` en `instrumento` con un "
        "Monte Carlo alimentado por los cuantiles P10/P50/P90 del modelo LightGBM (año 1, "
        "condiciones actuales del índice) y del baseline histórico (años siguientes). "
        "Devuelve escenarios P10/P50/P90, probabilidad de pérdida, rendimiento anualizado del "
        "escenario central, trayectorias para graficar y supuestos. Se guarda en la BD. "
        "Herramienta educativa. No constituye asesoría financiera."
    ),
    responses={
        404: {"description": "Usuario anónimo o instrumento no registrado."},
        422: {"description": "Parámetros inválidos (monto, plazo o instrumento)."},
        503: {"description": "Modelo no cargado o BD no disponible."},
    },
)
def crear(
    entrada: SimulacionIn,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    contexto: Annotated[ContextoMC, Depends(requerir_contexto)],
) -> SimulacionOut:
    """Corre y guarda una simulación."""
    try:
        instrumento = buscar_instrumento(db, entrada.instrumento)
        if instrumento is None:
            raise HTTPException(
                status.HTTP_404_NOT_FOUND,
                f"El instrumento {entrada.instrumento} no está registrado en la BD "
                "(ejecute `uv run python -m api.services.seed`).",
            )
        usuario = resolver_usuario(db, entrada.usuario_id, entrada.alias)
        sim = crear_simulacion(
            db,
            monto=entrada.monto,
            plazo_anios=entrada.plazo_anios,
            instrumento_id=instrumento.id,
            clave=instrumento.clave,
            contexto=contexto,
            settings=settings,
            usuario=usuario,
        )
    except ErrorSimulacion as exc:
        db.rollback()
        raise HTTPException(exc.codigo, exc.mensaje) from exc
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, ERROR_BD) from exc
    return SimulacionOut.model_validate(a_respuesta(sim))


@router.get(
    "/{simulacion_id}",
    response_model=SimulacionOut,
    summary="Consultar una simulación guardada",
    description="Devuelve una simulación previamente creada, con sus escenarios y "
    "trayectorias, tal como se guardó en la BD.",
    responses={404: {"description": "La simulación no existe."}},
)
def obtener(
    simulacion_id: uuid.UUID,
    db: Annotated[Session, Depends(get_db)],
) -> SimulacionOut:
    """Simulación por id."""
    try:
        sim = db.get(Simulacion, simulacion_id)
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, ERROR_BD) from exc
    if sim is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"No existe la simulación {simulacion_id}.")
    return SimulacionOut.model_validate(a_respuesta(sim))
