"""Resumen de mercado para el Inicio: indicadores de México, cierres e historia mensual.

Lee las series limpias que deja el ETL en `data/processed/series/` (solo lectura). El
resultado se guarda en caché por fecha de modificación de los archivos, así que un ETL
nuevo se refleja sin reiniciar la API.
"""

import logging
import math
from functools import lru_cache
from pathlib import Path
from typing import Any

import pandas as pd

from core.config import Settings

log = logging.getLogger(__name__)

# clave -> etiqueta corta del ticker (orden de aparición).
COTIZACIONES: dict[str, str] = {
    "^GSPC": "S&P500",
    "^IXIC": "NASDAQ",
    "SPY": "SPY",
    "VOO": "VOO",
    "QQQ": "QQQ",
    "^VIX": "VIX",
}
SERIES_MACRO = ("inpc", "cetes28", "tasa_objetivo", "tipo_cambio_fix")
FUENTE = "Banxico (SIE) y cierres de mercado procesados por el ETL"


class SinDatosMercado(Exception):
    """No hay series procesadas para armar el resumen."""


def directorio_series(settings: Settings) -> Path:
    """Carpeta de series limpias del ETL."""
    return Path(settings.data_dir) / "processed" / "series"


def _archivo(clave: str) -> str:
    """Nombre de archivo de una serie (los tickers se guardan sin '^')."""
    return f"{clave.lstrip('^')}.parquet"


def _num(valor: Any) -> float | None:
    """float sin NaN."""
    try:
        x = float(valor)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(x) else x


def _columna(df: pd.DataFrame | None, preferida: str) -> pd.Series | None:
    """Serie ordenada y sin nulos de `preferida` (o `close`)."""
    if df is None or df.empty:
        return None
    col = preferida if preferida in df.columns else ("close" if "close" in df else None)
    if col is None:
        return None
    s = df[col].dropna().sort_index()
    s.index = pd.to_datetime(s.index)
    return s if not s.empty else None


def cambio_12m(serie: pd.Series) -> float | None:
    """Cambio entre el último dato y el último dato con fecha <= (última - 365 días)."""
    previa = serie[serie.index <= serie.index[-1] - pd.Timedelta(days=365)]
    if previa.empty or previa.iloc[-1] == 0:
        return None
    return float(serie.iloc[-1] / previa.iloc[-1] - 1)


def cotizacion(clave: str, serie: pd.Series) -> dict[str, Any]:
    """Último cierre, cambio diario y cambio a 12 meses."""
    cambio = float(serie.iloc[-1] / serie.iloc[-2] - 1) if len(serie) > 1 else None
    return {
        "clave": clave,
        "etiqueta": COTIZACIONES.get(clave, clave),
        "ultimo": float(serie.iloc[-1]),
        "fecha": serie.index[-1].date().isoformat(),
        "cambio_1d": cambio,
        "rendimiento_12m": cambio_12m(serie),
    }


def inflacion_anual(inpc: pd.Series) -> pd.Series:
    """Inflación anual mensual: INPC_t / INPC_{t-12 meses} - 1."""
    mensual = inpc.resample("MS").last().dropna()
    return (mensual / mensual.shift(12) - 1).dropna()


def historia_mensual(inpc: pd.Series | None, cetes: pd.Series | None, desde: int) -> list[dict]:
    """Serie mensual (INPC, inflación anual y CETES promedio) desde el año `desde`."""
    columnas: dict[str, pd.Series] = {}
    if inpc is not None:
        columnas["inpc"] = inpc.resample("MS").last()
        columnas["inflacion_anual"] = inflacion_anual(inpc)
    if cetes is not None:
        columnas["cetes28"] = cetes.resample("MS").mean()
    if not columnas:
        return []
    df = pd.DataFrame(columnas)
    df = df[df.index >= pd.Timestamp(year=desde, month=1, day=1)].dropna(how="all")
    return [
        {
            "fecha": f.date().isoformat(),
            **{c: _num(fila.get(c)) for c in ("inpc", "inflacion_anual", "cetes28")},
        }
        for f, fila in df.iterrows()
    ]


def armar_resumen(series: dict[str, pd.DataFrame], desde: int) -> dict[str, Any]:
    """Resumen a partir de DataFrames ya leídos (clave -> DataFrame con índice de fechas)."""
    inpc = _columna(series.get("inpc"), "inpc")
    cetes = _columna(series.get("cetes28"), "cetes28")
    objetivo = _columna(series.get("tasa_objetivo"), "tasa_objetivo")
    fix = _columna(series.get("tipo_cambio_fix"), "tipo_cambio_fix")
    vix = _columna(series.get("^VIX"), "close")

    infl = inflacion_anual(inpc) if inpc is not None else None
    pi = float(infl.iloc[-1]) if infl is not None and not infl.empty else None
    tasa = float(cetes.iloc[-1]) if cetes is not None else None
    real = (1 + tasa / 100) / (1 + pi) - 1 if tasa is not None and pi is not None else None

    cotizaciones = []
    for clave in COTIZACIONES:
        s = _columna(series.get(clave), "close")
        if s is not None:
            cotizaciones.append(cotizacion(clave, s))
    if not cotizaciones and inpc is None and cetes is None:
        raise SinDatosMercado("No hay series procesadas (ejecute el ETL).")

    fechas = [s.index[-1] for s in (inpc, cetes, fix, vix) if s is not None]
    fechas += [pd.Timestamp(c["fecha"]) for c in cotizaciones]
    return {
        "fecha_datos": max(fechas).date().isoformat() if fechas else None,
        "indicadores": {
            "inflacion_anual": pi,
            "inflacion_fecha": infl.index[-1].date().isoformat() if pi is not None else None,
            "cetes28": tasa,
            "cetes28_fecha": cetes.index[-1].date().isoformat() if cetes is not None else None,
            "tasa_real": real,
            "tasa_objetivo": float(objetivo.iloc[-1]) if objetivo is not None else None,
            "tipo_cambio": float(fix.iloc[-1]) if fix is not None else None,
            "tipo_cambio_cambio_1d": (
                float(fix.iloc[-1] / fix.iloc[-2] - 1) if fix is not None and len(fix) > 1 else None
            ),
            "vix": float(vix.iloc[-1]) if vix is not None else None,
        },
        "cotizaciones": cotizaciones,
        "historia": historia_mensual(inpc, cetes, desde),
        "fuente": FUENTE,
    }


def _leer_series(directorio: Path) -> dict[str, pd.DataFrame]:
    """Lee las series disponibles; las que faltan o fallan se omiten."""
    series: dict[str, pd.DataFrame] = {}
    for clave in (*COTIZACIONES, *SERIES_MACRO):
        ruta = directorio / _archivo(clave)
        if not ruta.exists():
            continue
        try:
            series[clave] = pd.read_parquet(ruta)
        except Exception as exc:  # noqa: BLE001 - una serie dañada no tumba el resumen
            log.warning("No se pudo leer %s: %s", ruta.name, type(exc).__name__)
    return series


def _huella(directorio: Path) -> tuple[tuple[str, float], ...]:
    """(archivo, mtime) de las series: llave de caché."""
    rutas = [directorio / _archivo(c) for c in (*COTIZACIONES, *SERIES_MACRO)]
    return tuple((r.name, r.stat().st_mtime) for r in rutas if r.exists())


@lru_cache(maxsize=16)
def _resumen_cacheado(
    directorio: str, desde: int, huella: tuple[tuple[str, float], ...]
) -> dict[str, Any]:
    """Resumen en caché por carpeta, año inicial y huella de archivos."""
    return armar_resumen(_leer_series(Path(directorio)), desde)


def resumen_mercado(settings: Settings, desde: int = 2000) -> dict[str, Any]:
    """Resumen de mercado. Lanza `SinDatosMercado` si no hay series."""
    directorio = directorio_series(settings)
    huella = _huella(directorio)
    if not huella:
        raise SinDatosMercado("No hay series procesadas (ejecute el ETL).")
    return _resumen_cacheado(str(directorio), desde, huella)
