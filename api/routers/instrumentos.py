"""Router del catálogo de instrumentos."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from api.schemas.instrumentos import InstrumentoOut, InstrumentosOut
from api.services.instrumentos import listar_instrumentos
from core.config import Settings, get_settings
from core.db import get_db

router = APIRouter(prefix="/instrumentos", tags=["Instrumentos"])


@router.get(
    "",
    response_model=InstrumentosOut,
    summary="Catálogo de instrumentos",
    description="Lista los instrumentos disponibles (índices, ETFs y CETES 28) con su perfil "
    "de riesgo obtenido por K-Means sobre ventanas móviles de 3 años (rendimiento, "
    "volatilidad, caída máxima y Sharpe). Lee de la BD; si no está disponible, del CSV de "
    "perfiles del modelo de producción.",
)
def instrumentos(
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> InstrumentosOut:
    """Catálogo con perfiles de riesgo."""
    fuente, filas = listar_instrumentos(db, settings)
    return InstrumentosOut(
        fuente=fuente,
        instrumentos=[InstrumentoOut.model_validate(f) for f in filas],
    )
