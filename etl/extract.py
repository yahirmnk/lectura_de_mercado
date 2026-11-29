"""Extracción de datos crudos: yfinance, API SIE de Banxico y FRED.

Las funciones devuelven DataFrames *crudos* (sin limpiar). Banxico se guarda con
`fecha` y `dato` como texto, tal como llegan (incluye "N/E"), para poder auditar.
"""

import logging
from datetime import date, timedelta

import pandas as pd

from core.config import Settings
from etl.http import con_reintentos, crear_sesion

logger = logging.getLogger(__name__)


class ConfigFaltanteError(RuntimeError):
    """Se lanza cuando falta una credencial necesaria en la configuración."""


# ---------------------------------------------------------------- yfinance
def extract_yfinance(ticker: str, settings: Settings) -> pd.DataFrame:
    """Descarga el histórico diario máximo (precios ajustados) de un ticker."""
    import yfinance as yf

    def _descargar() -> pd.DataFrame:
        df = yf.download(
            ticker,
            period="max",
            interval="1d",
            auto_adjust=True,
            progress=False,
            threads=False,
            multi_level_index=False,
        )
        if df is None or df.empty:
            raise RuntimeError(f"yfinance devolvió un DataFrame vacío para {ticker}")
        return df

    df = con_reintentos(
        _descargar, settings.http_retries, settings.http_backoff, f"yfinance {ticker}"
    )
    df = df.reset_index()
    df.columns = [str(c).lower() for c in df.columns]
    df = df.rename(columns={"date": "fecha"})
    df.insert(0, "ticker", ticker)
    return df


# ---------------------------------------------------------------- Banxico
def parse_banxico_json(payload: dict) -> pd.DataFrame:
    """Convierte la respuesta JSON del SIE en un DataFrame crudo (texto).

    Columnas: `serie`, `fecha` (dd/mm/yyyy) y `dato` (texto, puede ser "N/E").
    """
    filas: list[dict[str, str]] = []
    for serie in payload.get("bmx", {}).get("series", []):
        id_serie = serie.get("idSerie", "")
        for obs in serie.get("datos", []) or []:
            filas.append(
                {"serie": id_serie, "fecha": str(obs.get("fecha")), "dato": str(obs.get("dato"))}
            )
    return pd.DataFrame(filas, columns=["serie", "fecha", "dato"])


def _rangos_por_anios(inicio: date, fin: date, anios: int) -> list[tuple[date, date]]:
    """Divide [inicio, fin] en tramos de `anios` años para consultas acotadas."""
    rangos: list[tuple[date, date]] = []
    actual = inicio
    while actual <= fin:
        siguiente = (pd.Timestamp(actual) + pd.DateOffset(years=anios)).date()
        tope = min(fin, siguiente - timedelta(days=1))
        rangos.append((actual, tope))
        actual = siguiente
    return rangos


def extract_banxico(serie_id: str, settings: Settings, fin: date | None = None) -> pd.DataFrame:
    """Descarga una serie del SIE de Banxico en tramos y la devuelve cruda."""
    if not settings.banxico_token:
        raise ConfigFaltanteError(
            "Falta BANXICO_TOKEN en la configuración (.env). Solicítalo en "
            "https://www.banxico.org.mx/SieAPIRest/service/v1/token"
        )
    inicio = pd.Timestamp(settings.etl_start_date).date()
    fin = fin or date.today()
    sesion = crear_sesion(settings.http_retries, settings.http_backoff)
    sesion.headers.update({"Bmx-Token": settings.banxico_token})

    partes: list[pd.DataFrame] = []
    for desde, hasta in _rangos_por_anios(inicio, fin, settings.banxico_chunk_years):
        url = (
            f"{settings.banxico_base_url}/series/{serie_id}/datos/{desde:%Y-%m-%d}/{hasta:%Y-%m-%d}"
        )

        def _consultar(url: str = url) -> dict:
            resp = sesion.get(url, timeout=settings.http_timeout)
            resp.raise_for_status()
            return resp.json()

        payload = con_reintentos(
            _consultar, settings.http_retries, settings.http_backoff, f"Banxico {serie_id}"
        )
        partes.append(parse_banxico_json(payload))
    df = pd.concat(partes, ignore_index=True) if partes else parse_banxico_json({})
    if df.empty:
        raise RuntimeError(f"Banxico no devolvió datos para {serie_id}")
    return df


# ---------------------------------------------------------------- FRED
def extract_fred(serie_id: str, settings: Settings) -> pd.DataFrame:
    """Descarga una serie de FRED completa desde `etl_start_date`."""
    if not settings.fred_api_key:
        raise ConfigFaltanteError(
            "Falta FRED_API_KEY en la configuración (.env). Solicítala en "
            "https://fred.stlouisfed.org/docs/api/api_key.html"
        )
    from fredapi import Fred

    fred = Fred(api_key=settings.fred_api_key)

    def _descargar() -> pd.Series:
        return fred.get_series(serie_id, observation_start=settings.etl_start_date)

    serie = con_reintentos(
        _descargar, settings.http_retries, settings.http_backoff, f"FRED {serie_id}"
    )
    df = serie.rename("valor").rename_axis("fecha").reset_index()
    df.insert(0, "serie", serie_id)
    return df
