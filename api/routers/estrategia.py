"""Router del backtest histórico de la estrategia P10 (Mejora 3, ADR-008)."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status

from api.deps import get_estado
from api.schemas.estrategia import BacktestOut, Moneda
from api.services.estado import EstadoModelos
from api.services.estrategia import armar_backtest, ticker_o_default

router = APIRouter(prefix="/estrategia", tags=["Estrategia"])

MENSAJE_503 = (
    "El backtest aún no se ha generado (faltan metadata.json y curvas.json de la estrategia "
    "en models/). Ejecute `uv run python -m ml.estrategia` y reinicie la API."
)


@router.get(
    "/backtest",
    response_model=BacktestOut,
    summary="Backtest histórico de la estrategia P10",
    description=(
        "**Backtest histórico con fines educativos** de una estrategia cuantitativa mensual: "
        "estar invertido en el índice solo si el P10 predicho (walk-forward, fuera de "
        "muestra) supera un umbral; si no, pasar a CETES 28. Se compara contra comprar y "
        "mantener y contra CETES, en MXN (caso principal) o USD.\n\n"
        "Horizonte y umbral se eligieron **solo con validación** (2004-12 -> 2022-08); el "
        "test (2022-11 -> 2025-11) se evaluó una sola vez con la configuración congelada "
        "(ADR-008). Según la conclusión de la metadata, **en test la estrategia empata con "
        "comprar y mantener** (la señal nunca salió del índice) y ambas superan a CETES; "
        "la conclusión textual del ticker viene en `conclusion`.\n\n"
        "Incluye métricas (rendimiento y volatilidad anualizados, Sharpe sobre CETES, caída "
        "máxima, operaciones), curvas de capital base 100 por mes y la rejilla de validación "
        "del ticker. Resultados pasados no garantizan resultados futuros."
    ),
    responses={
        422: {"description": "Ticker fuera del backtest o moneda distinta de MXN/USD."},
        503: {"description": "El backtest aún no se ha generado."},
    },
)
def backtest(
    estado: Annotated[EstadoModelos, Depends(get_estado)],
    ticker: Annotated[
        str | None,
        Query(
            description="Índice del backtest; por defecto el activo principal (^GSPC).",
            examples=["^GSPC"],
        ),
    ] = None,
    moneda: Annotated[Moneda, Query(description="Moneda de las métricas y curvas.")] = "MXN",
    idioma: Annotated[
        Literal["es", "en"], Query(description="Idioma de la conclusión (es | en).")
    ] = "es",
) -> BacktestOut:
    """Métricas, curvas y rejilla del backtest para un ticker y una moneda."""
    if estado.estrategia is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, MENSAJE_503)
    elegido = ticker_o_default(estado.estrategia, ticker)
    if elegido is None:
        activos = ", ".join(estado.estrategia.get("activos") or [])
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            f"Ticker '{ticker}' fuera del backtest. Opciones: {activos}.",
        )
    return BacktestOut.model_validate(armar_backtest(estado.estrategia, elegido, moneda, idioma))
