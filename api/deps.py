"""Dependencias compartidas de FastAPI."""

from fastapi import HTTPException, Request, status

from api.services.estado import EstadoModelos
from ml.montecarlo import ContextoMC


def get_estado(request: Request) -> EstadoModelos:
    """Estado de modelos cargado en el lifespan (vacío si la app no arrancó con lifespan)."""
    estado = getattr(request.app.state, "modelos", None)
    return estado if isinstance(estado, EstadoModelos) else EstadoModelos()


def requerir_contexto(request: Request) -> ContextoMC:
    """Contexto de Monte Carlo; 503 si no se cargaron los artefactos del modelo."""
    estado = get_estado(request)
    if estado.contexto is None:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "El modelo no está cargado (faltan artefactos en models/ o datos procesados). "
            "Ejecute el ETL y el entrenamiento y reinicie la API.",
        )
    return estado.contexto
