"""Catálogo de instrumentos: datos descriptivos fijos + perfiles de riesgo del K-Means (CSV)."""

import math
from pathlib import Path
from typing import Any

import pandas as pd

from core.config import Settings
from ml.registry import directorio_version

# Datos descriptivos (sin marcas de terceros en la interfaz: nombres genéricos).
CATALOGO: dict[str, dict[str, Any]] = {
    "^GSPC": {"nombre": "Índice S&P 500", "tipo": "indice", "moneda": "USD"},
    "^IXIC": {"nombre": "Índice Nasdaq Composite", "tipo": "indice", "moneda": "USD"},
    "SPY": {"nombre": "ETF que replica el S&P 500", "tipo": "etf", "moneda": "USD"},
    "VOO": {"nombre": "ETF de bajo costo sobre el S&P 500", "tipo": "etf", "moneda": "USD"},
    "QQQ": {"nombre": "ETF que replica el Nasdaq-100", "tipo": "etf", "moneda": "USD"},
    "CETES28": {"nombre": "CETES a 28 días", "tipo": "bancario", "moneda": "MXN"},
}

COLUMNAS_METRICAS = ("rendimiento_anual", "volatilidad_anual", "drawdown_maximo", "sharpe")


def _num(valor: Any) -> float | None:
    """Convierte a float y descarta NaN."""
    if valor is None:
        return None
    try:
        x = float(valor)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) else x


def indice_referencia(clave: str, settings: Settings) -> str | None:
    """Índice cuyas variables usa el modelo para el instrumento."""
    if clave in settings.ml_train_tickers:
        return clave
    return settings.ml_etf_index_map.get(clave)


def ruta_perfiles(settings: Settings, version: str | None = None) -> Path:
    """CSV de perfiles de riesgo de la versión de producción."""
    return (
        directorio_version(settings, version or settings.model_version_produccion)
        / "perfiles_riesgo.csv"
    )


def instrumentos_desde_csv(settings: Settings, version: str | None = None) -> list[dict[str, Any]]:
    """Filas del catálogo combinando `CATALOGO` con `perfiles_riesgo.csv` (si existe)."""
    ruta = ruta_perfiles(settings, version)
    perfiles: dict[str, dict[str, Any]] = {}
    if ruta.exists():
        perfiles = {str(r["instrumento"]): r for r in pd.read_csv(ruta).to_dict(orient="records")}
    filas = []
    for clave, base in CATALOGO.items():
        p = perfiles.get(clave, {})
        n = _num(p.get("n_ventanas"))
        filas.append(
            {
                "clave": clave,
                **base,
                "indice_referencia": indice_referencia(clave, settings),
                "perfil_riesgo": p.get("perfil"),
                "pct_ventanas_agresivo": _num(p.get("prop_agresivo")),
                **{c: _num(p.get(c)) for c in COLUMNAS_METRICAS},
                "n_ventanas": int(n) if n is not None else None,
                "activo": True,
            }
        )
    return filas
