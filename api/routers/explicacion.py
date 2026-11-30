"""Router de explicaciones en lenguaje natural (LLM)."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from api.models import Simulacion
from api.schemas.comun import AVISOS
from api.schemas.explicacion import ExplicacionIn, ExplicacionOut
from api.services.explicacion import explicar
from api.services.simulaciones import a_respuesta
from core.config import Settings, get_settings
from core.db import get_db

router = APIRouter(prefix="/explicacion", tags=["Explicación (LLM)"])


@router.post(
    "",
    response_model=ExplicacionOut,
    summary="Explicar un resultado en lenguaje natural",
    description=(
        "Genera una explicación sencilla de los escenarios P10/P50/P90, la probabilidad de "
        "pérdida y la nota de moneda de una simulación. Si hay `GEMINI_API_KEY`, la "
        "redacta Gemini (sin recomendaciones de compra o venta); si no hay llave o la llamada "
        "falla, devuelve una explicación de plantilla con los mismos números. El campo "
        "`fuente` indica cuál se usó. En acciones individuales la explicación menciona el "
        "sesgo de supervivencia y usa la moneda de la acción (MXN para WALMEX.MX). Al LLM "
        "solo se envía una lista blanca de números y notas: nunca ids ni alias."
    ),
    responses={404: {"description": "La simulación no existe."}},
)
def explicacion(
    entrada: ExplicacionIn,
    db: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> ExplicacionOut:
    """Explica una simulación guardada o un resultado enviado en el cuerpo."""
    if entrada.simulacion_id is not None:
        try:
            sim = db.get(Simulacion, entrada.simulacion_id)
        except SQLAlchemyError as exc:
            db.rollback()
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                "La base de datos no está disponible; envíe el `resultado` en el cuerpo.",
            ) from exc
        if sim is None:
            raise HTTPException(
                status.HTTP_404_NOT_FOUND, f"No existe la simulación {entrada.simulacion_id}."
            )
        resultado = a_respuesta(sim)
    else:
        resultado = entrada.resultado or {}
    texto, fuente, modelo = explicar(resultado, settings, entrada.idioma)
    return ExplicacionOut(
        texto=texto,
        fuente=fuente,
        modelo_llm=modelo,
        simulacion_id=entrada.simulacion_id,
        idioma=entrada.idioma,
        aviso=AVISOS[entrada.idioma],
    )
