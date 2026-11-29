"""Router del catálogo de instrumentos."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from api.deps import get_estado
from api.schemas.instrumentos import InstrumentoOut, InstrumentosOut
from api.services.catalogo import disponibilidad, enriquecer, k_kmeans, version_kmeans
from api.services.estado import EstadoModelos
from api.services.instrumentos import listar_instrumentos
from core.config import Settings, get_settings
from core.db import get_db

router = APIRouter(prefix="/instrumentos", tags=["Instrumentos"])


@router.get(
    "",
    response_model=InstrumentosOut,
    summary="Catálogo de instrumentos",
    description=(
        "Lista los instrumentos (índices, ETFs, acciones individuales MSFT, NVDA y WALMEX.MX "
        "y CETES 28) con su perfil de riesgo obtenido por K-Means sobre ventanas móviles de 3 "
        "años (rendimiento, volatilidad, caída máxima y Sharpe).\n\n"
        "- `tipo`: `indice`, `etf`, `accion` o `bancario`; `moneda`: USD o MXN (WALMEX.MX y "
        "CETES28 en MXN).\n"
        "- `disponible` y `horizontes`: si se puede simular ahora y con qué horizontes (las "
        "acciones solo con `largo_12m`).\n"
        "- `nota_sesgo`: solo acciones, aviso de sesgo de supervivencia.\n"
        "- `version_kmeans` y `k`: de qué K-Means salen los perfiles (el que incluye "
        "acciones, k = 6, si existe; si no, el de producción).\n\n"
        "Lee de la BD; si no está disponible, del CSV de perfiles."
    ),
)
def instrumentos(
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
    estado: Annotated[EstadoModelos, Depends(get_estado)],
) -> InstrumentosOut:
    """Catálogo con perfiles de riesgo y disponibilidad."""
    fuente, filas = listar_instrumentos(db, settings)
    disp = disponibilidad(estado.contexto, settings)
    version = version_kmeans(settings)
    return InstrumentosOut(
        fuente=fuente,
        version_kmeans=version,
        k=k_kmeans(settings, version),
        instrumentos=[InstrumentoOut.model_validate(enriquecer(f, disp)) for f in filas],
    )
