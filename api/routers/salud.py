"""Router de salud del servicio."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from api.deps import get_estado
from api.schemas.salud import SaludOut
from api.services.estado import EstadoModelos
from api.services.horizontes import disponibles
from core.db import bd_disponible, get_db

router = APIRouter(tags=["Sistema"])


@router.get(
    "/salud",
    response_model=SaludOut,
    summary="Estado del servicio",
    description="Indica si la API responde, si el modelo de producción está cargado (y su "
    "versión), qué horizontes de proyección se pueden simular, si las acciones individuales "
    "están disponibles, si el backtest de la estrategia está cargado "
    "y si PostgreSQL está accesible. Nunca falla aunque la BD esté caída.",
)
def salud(
    db: Annotated[Session, Depends(get_db)],
    estado: Annotated[EstadoModelos, Depends(get_estado)],
) -> SaludOut:
    """Verifica API, modelo y BD."""
    return SaludOut(
        estado="ok",
        modelo_cargado=estado.modelo_cargado,
        version_modelo=estado.contexto.version if estado.contexto else None,
        bd_conectada=bd_disponible(db),
        horizontes_disponibles=disponibles(estado.contexto),
        acciones_disponibles=estado.contexto is not None and estado.contexto.acciones is not None,
        estrategia_disponible=estado.estrategia_disponible,
    )
