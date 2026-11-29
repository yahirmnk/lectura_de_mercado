"""Router del resumen de mercado (indicadores, cierres e historia para el Inicio)."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status

from api.schemas.mercado import MercadoOut
from api.services.mercado import SinDatosMercado, resumen_mercado
from core.config import Settings, get_settings

router = APIRouter(prefix="/mercado", tags=["Mercado"])


@router.get(
    "/resumen",
    response_model=MercadoOut,
    summary="Resumen de mercado",
    description=(
        "Indicadores vigentes de México (inflación anual del INPC, CETES 28, tasa real, tasa "
        "objetivo y tipo de cambio FIX), último cierre con cambio diario y a 12 meses de los "
        "índices y ETFs del catálogo y del índice de volatilidad, e historia mensual de INPC, "
        "inflación y CETES desde el año `desde`. Sale de las series procesadas por el ETL."
    ),
    responses={503: {"description": "No hay series procesadas (falta correr el ETL)."}},
)
def resumen(
    settings: Annotated[Settings, Depends(get_settings)],
    desde: Annotated[
        int, Query(ge=1985, le=2100, description="Año inicial de la historia mensual.")
    ] = 2000,
) -> MercadoOut:
    """Resumen de mercado para el Inicio."""
    try:
        return MercadoOut.model_validate(resumen_mercado(settings, desde))
    except SinDatosMercado as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc
