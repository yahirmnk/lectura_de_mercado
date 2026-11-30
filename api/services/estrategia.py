"""Armado de /estrategia/backtest a partir de los resultados cargados en el lifespan."""

from typing import Any

from api.schemas.comun import AVISO

SERIES = ("estrategia", "comprar_mantener", "cetes")
PERIODOS = ("validacion", "test")
CAMPOS_REJILLA = (
    "horizonte",
    "umbral",
    "sharpe",
    "operaciones",
    "puntaje",
    "sharpe_suavizado",
    "rendimiento_anualizado",
)


def ticker_o_default(resultados: dict[str, Any], ticker: str | None) -> str | None:
    """Ticker pedido o el activo principal; None si no está entre los activos del backtest."""
    elegido = ticker or resultados.get("activo_principal")
    return elegido if elegido in (resultados.get("activos") or []) else None


def _rejilla(resultados: dict[str, Any], ticker: str) -> list[dict[str, Any]]:
    """Rejilla de validación del ticker (dict por ticker, o lista filtrada por `ticker`)."""
    rejilla = (resultados.get("metadata") or {}).get("rejilla_validacion") or []
    if isinstance(rejilla, dict):
        filas = rejilla.get(ticker) or []
    else:
        filas = [f for f in rejilla if f.get("ticker", ticker) == ticker]
    return [{k: f.get(k) for k in CAMPOS_REJILLA} for f in filas]


def _conclusion(resultados: dict[str, Any], ticker: str, moneda: str, idioma: str = "es") -> str:
    """Conclusión con las cifras de la moneda e idioma pedidos.

    Si no se puede armar, la guardada (MXN, en español); en inglés, vacía (la interfaz no la
    muestra en lugar de mostrarla en otro idioma).
    """
    from ml.estrategia import conclusion_activo

    try:
        return conclusion_activo(resultados, ticker, moneda, idioma)
    except (KeyError, TypeError, ValueError):
        if idioma == "en":
            return ""
        return (resultados.get("conclusion") or {}).get(ticker, "")


def armar_backtest(
    resultados: dict[str, Any], ticker: str, moneda: str, idioma: str = "es"
) -> dict[str, Any]:
    """Respuesta del backtest para un ticker, una moneda y un idioma de la conclusión."""
    metricas_t = resultados["metricas"][ticker]
    curvas_t = resultados["curvas"].get(ticker) or {}
    metricas = {}
    for periodo in PERIODOS:
        bloque = metricas_t[periodo]
        por_moneda = bloque[moneda]
        metricas[periodo] = {
            "inicio": bloque.get("inicio"),
            "fin": bloque.get("fin"),
            "n_meses": bloque.get("n_meses"),
            **{s: por_moneda.get(s) or {} for s in SERIES},
        }
    return {
        "version": resultados["version"],
        "ticker": ticker,
        "moneda": moneda,
        "activos": list(resultados["activos"]),
        "eleccion": resultados["eleccion"][ticker],
        "metricas": metricas,
        "curvas": {p: (curvas_t.get(p) or {}).get(moneda) or [] for p in PERIODOS},
        "rejilla_validacion": _rejilla(resultados, ticker),
        "supuestos": {k: str(v) for k, v in (resultados.get("supuestos") or {}).items()},
        "conclusion": _conclusion(resultados, ticker, moneda, idioma),
        "idioma": idioma,
        "nota_adr008": resultados.get("nota_adr008"),
        "aviso": AVISO,
    }
