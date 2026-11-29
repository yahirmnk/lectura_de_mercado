"""Router de simulaciones de Monte Carlo."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from api.deps import get_estado, requerir_contexto
from api.models import Simulacion
from api.schemas.simulaciones import HorizontesOut, SimulacionIn, SimulacionOut
from api.services.estado import EstadoModelos
from api.services.horizontes import MENSAJE_CORTO_NO_DISPONIBLE, listar_horizontes
from api.services.instrumentos import buscar_instrumento
from api.services.simulaciones import (
    MENSAJE_ACCION_SOLO_LARGO,
    ErrorSimulacion,
    a_respuesta,
    crear_simulacion,
    mensaje_accion_no_disponible,
    resolver_usuario,
)
from core.config import Settings, get_settings
from core.db import get_db
from ml.montecarlo import ContextoMC

router = APIRouter(prefix="/simulaciones", tags=["Simulaciones"])

ERROR_BD = "La base de datos no está disponible; intente más tarde."


@router.get(
    "/horizontes",
    response_model=HorizontesOut,
    summary="Horizontes de proyección disponibles",
    description=(
        "Lista los valores que acepta el campo `horizonte` de POST /simulaciones: "
        "`largo_12m` (modelo de 12 meses; el plazo lo elige el usuario en años), `corto_3m` "
        "y `corto_1m` (el plazo es el horizonte). Para cada uno indica la etiqueta en "
        "español, los meses, si está disponible con los modelos cargados y, si no, el motivo. "
        "Nunca falla: sin modelo cargado todos aparecen como no disponibles."
    ),
)
def horizontes(estado: Annotated[EstadoModelos, Depends(get_estado)]) -> HorizontesOut:
    """Catálogo de horizontes con su disponibilidad."""
    return HorizontesOut.model_validate(listar_horizontes(estado.contexto))


@router.post(
    "",
    response_model=SimulacionOut,
    status_code=status.HTTP_201_CREATED,
    summary="Simular escenarios de inversión",
    description=(
        "Proyecta el valor final de `monto` invertido en `instrumento` con un Monte Carlo "
        "alimentado por los cuantiles P10/P50/P90 de un modelo LightGBM de regresión "
        "cuantílica.\n\n"
        "- `horizonte = largo_12m` (por defecto): el plazo es `plazo_anios` (1 a 30). Año 1 "
        "con el modelo de 12 meses en las condiciones actuales del índice; años siguientes con "
        "el baseline histórico.\n"
        "- `horizonte = corto_3m` o `corto_1m`: el plazo es el horizonte (3 o 1 meses) y "
        "`plazo_anios` se ignora; se usan los modelos de corto plazo. La respuesta agrega "
        "`cuantiles_horizonte_simple` y `cuantiles_base_simple`.\n"
        "- Acciones individuales (`MSFT`, `NVDA`, `WALMEX.MX`; solo `largo_12m`): año 1 con "
        "la alternativa elegida por validación walk-forward para cada acción (`modelo` "
        "LightGBM apilado o `baseline` histórico propio, ver `alternativa_anio1`) y años "
        "siguientes con el baseline propio. WALMEX.MX se proyecta en MXN. La respuesta trae "
        "`nota_sesgo` (sesgo de supervivencia); en el resto de instrumentos es None.\n\n"
        "Devuelve escenarios P10/P50/P90, probabilidad de pérdida, rendimiento anualizado del "
        "escenario central, `horizonte`, `plazo_meses`, `tipo`, `moneda`, trayectorias para "
        "graficar y supuestos. Se guarda en la BD. Herramienta educativa. No constituye "
        "asesoría financiera."
    ),
    responses={
        404: {"description": "Usuario anónimo o instrumento no registrado."},
        422: {"description": "Parámetros inválidos (monto, plazo, instrumento u horizonte)."},
        503: {
            "description": "Modelo no cargado, horizonte corto sin modelos entrenados, acción "
            "con horizonte corto, acción sin modelos cargados o BD no disponible.",
            "content": {
                "application/json": {
                    "examples": {
                        "corto_sin_modelos": {
                            "summary": "Horizonte corto sin modelos",
                            "value": {"detail": MENSAJE_CORTO_NO_DISPONIBLE},
                        },
                        "accion_corto": {
                            "summary": "Acción con horizonte corto",
                            "value": {"detail": MENSAJE_ACCION_SOLO_LARGO},
                        },
                        "accion_no_disponible": {
                            "summary": "Acción sin modelos cargados",
                            "value": {"detail": mensaje_accion_no_disponible("NVDA")},
                        },
                    }
                }
            },
        },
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
            horizonte=entrada.horizonte,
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
