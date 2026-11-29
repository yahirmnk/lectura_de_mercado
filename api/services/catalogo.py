"""Catálogo de instrumentos: datos descriptivos fijos + perfiles de riesgo del K-Means (CSV).

Perfiles: se usa el K-Means con acciones (`model_version_acciones_produccion`, k = 6) para
TODOS los instrumentos si su `perfiles_riesgo.csv` existe; si no, el de
`model_version_produccion` (v2, k = 3).
"""

import json
import math
from pathlib import Path
from typing import Any

import pandas as pd

from core.config import Settings
from ml.montecarlo import NOTA_SESGO_ACCION, ContextoMC, instrumentos_disponibles
from ml.registry import directorio_version

# Datos descriptivos (sin marcas de terceros en la interfaz: nombres genéricos).
CATALOGO: dict[str, dict[str, Any]] = {
    "^GSPC": {"nombre": "Índice S&P 500", "tipo": "indice", "moneda": "USD"},
    "^IXIC": {"nombre": "Índice Nasdaq Composite", "tipo": "indice", "moneda": "USD"},
    "SPY": {"nombre": "ETF que replica el S&P 500", "tipo": "etf", "moneda": "USD"},
    "VOO": {"nombre": "ETF de bajo costo sobre el S&P 500", "tipo": "etf", "moneda": "USD"},
    "QQQ": {"nombre": "ETF que replica el Nasdaq-100", "tipo": "etf", "moneda": "USD"},
    "CETES28": {"nombre": "CETES a 28 días", "tipo": "bancario", "moneda": "MXN"},
    "MSFT": {
        "nombre": "Acción individual · empresa de software (EE. UU.)",
        "tipo": "accion",
        "moneda": "USD",
    },
    "NVDA": {
        "nombre": "Acción individual · empresa de semiconductores (EE. UU.)",
        "tipo": "accion",
        "moneda": "USD",
    },
    "WALMEX.MX": {
        "nombre": "Acción individual · cadena de autoservicio (México, BMV)",
        "tipo": "accion",
        "moneda": "MXN",
    },
}

COLUMNAS_METRICAS = ("rendimiento_anual", "volatilidad_anual", "drawdown_maximo", "sharpe")
# Columnas de proporción que cuentan como "agresivo" (k = 3: solo la primera existe).
COLUMNAS_AGRESIVO = ("prop_agresivo", "prop_muy agresivo")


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
    """Índice cuyas variables usa el modelo para el instrumento (None en acciones y CETES)."""
    if clave in settings.ml_train_tickers:
        return clave
    return settings.ml_etf_index_map.get(clave)


def version_kmeans(settings: Settings) -> str:
    """Versión cuyo K-Means da los perfiles: la de acciones si tiene CSV; si no, producción."""
    acciones = settings.model_version_acciones_produccion
    if (directorio_version(settings, acciones) / "perfiles_riesgo.csv").exists():
        return acciones
    return settings.model_version_produccion


def k_kmeans(settings: Settings, version: str | None = None) -> int | None:
    """k elegido del K-Means de `version` según su metadata.json (None si no se conoce)."""
    ruta = directorio_version(settings, version or version_kmeans(settings)) / "metadata.json"
    if not ruta.exists():
        return None
    try:
        k = (json.loads(ruta.read_text(encoding="utf-8")).get("kmeans") or {}).get("k_elegido")
    except (OSError, ValueError):
        return None
    return int(k) if k is not None else None


def ruta_perfiles(settings: Settings, version: str | None = None) -> Path:
    """CSV de perfiles de riesgo de `version` (por defecto, la de `version_kmeans`)."""
    return directorio_version(settings, version or version_kmeans(settings)) / "perfiles_riesgo.csv"


def _pct_agresivo(p: dict[str, Any]) -> float | None:
    """Fracción de ventanas en clústeres agresivos (agresivo + muy agresivo si existe)."""
    valores = [_num(p.get(c)) for c in COLUMNAS_AGRESIVO if c in p]
    valores = [v for v in valores if v is not None]
    return sum(valores) if valores else None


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
                "pct_ventanas_agresivo": _pct_agresivo(p),
                **{c: _num(p.get(c)) for c in COLUMNAS_METRICAS},
                "n_ventanas": int(n) if n is not None else None,
                "activo": True,
            }
        )
    return filas


def info_instrumento(clave: str, settings: Settings) -> dict[str, Any]:
    """Tipo y moneda de un instrumento (catálogo fijo con respaldo en `core.config`)."""
    base = CATALOGO.get(clave)
    if base is not None:
        return {"tipo": base["tipo"], "moneda": base["moneda"]}
    if clave.upper() == settings.cetes_instrument.upper():
        return {"tipo": "bancario", "moneda": "MXN"}
    return {"tipo": settings.tipo_ticker(clave), "moneda": settings.moneda_ticker(clave)}


def disponibilidad(contexto: ContextoMC | None, settings: Settings) -> dict[str, dict[str, Any]]:
    """Clave -> {disponible, horizontes, nota_sesgo} según el contexto de Monte Carlo cargado."""
    salida: dict[str, dict[str, Any]] = {}
    for item in instrumentos_disponibles(contexto, settings):
        salida[str(item["instrumento"])] = {
            "disponible": bool(item["disponible"]),
            "horizontes": list(item["horizontes"]),
            "nota_sesgo": item.get("nota_sesgo"),
        }
    return salida


def enriquecer(fila: Any, disp: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """Fila del catálogo (ORM o dict) + disponibilidad, horizontes y nota de sesgo."""
    datos = (
        dict(fila)
        if isinstance(fila, dict)
        else {
            c: getattr(fila, c)
            for c in (
                "clave",
                "nombre",
                "tipo",
                "moneda",
                "indice_referencia",
                "perfil_riesgo",
                "pct_ventanas_agresivo",
                *COLUMNAS_METRICAS,
                "n_ventanas",
                "activo",
            )
        }
    )
    d = disp.get(datos["clave"])
    es_accion = datos.get("tipo") == "accion"
    datos["disponible"] = bool(d and d["disponible"] and datos.get("activo", True))
    datos["horizontes"] = list(d["horizontes"]) if d and datos["disponible"] else []
    datos["nota_sesgo"] = ((d or {}).get("nota_sesgo") or NOTA_SESGO_ACCION) if es_accion else None
    return datos
