"""Limpieza de series crudas: tipos, fechas, duplicados, nulos y atípicos.

Criterios (ver también `vault/03-CRISP-DM/3-Preparacion-de-datos.md`):
- Fechas: se convierten a `datetime64` sin zona horaria y normalizadas a medianoche.
- Duplicados de fecha: se conserva la última observación publicada.
- Mercado: filas sin `close` (o con `close` <= 0) se descartan; `open/high/low` nulos se
  rellenan con el `close` del mismo día (no usa información futura).
- Acciones (`descartar_volumen_cero=True`): las filas con volumen 0 se descartan. En
  WALMEX.MX son días feriados o sin operación en la BMV que el proveedor rellena con el
  precio anterior; conservarlas mete rendimientos de 0 % falsos y desfasa las ventanas.
  A los índices NO se les aplica (el volumen histórico del S&P 500 viene en 0).
- Macro: "N/E", vacíos y valores fuera de rango físico se vuelven nulos y se descartan;
  la serie se alinea después con *as-of* (último valor publicado), nunca con interpolación.
- Atípicos: se MARCAN con una regla robusta que usa solo la ventana pasada (mediana/MAD
  desplazadas un día). No se borran: las crisis (1987, 2008, 2020) son información real.
"""

import numpy as np
import pandas as pd

COLUMNAS_PRECIO = ["open", "high", "low", "close", "volume"]

# Rangos físicos plausibles por serie (fuera de ellos el dato se considera inválido).
RANGOS_VALIDOS: dict[str, tuple[float, float]] = {
    "cetes28": (-5.0, 200.0),
    "tasa_objetivo": (-5.0, 100.0),
    "tipo_cambio_fix": (0.0001, 1000.0),
    "inpc": (0.0001, 10000.0),
    "fed_funds": (-5.0, 30.0),
    "us10y": (-5.0, 30.0),
}


def _normalizar_fechas(fechas: pd.Series, formato: str | None = None) -> pd.Series:
    """Convierte a datetime sin zona horaria, normalizado a medianoche."""
    convertidas = pd.to_datetime(fechas, format=formato, errors="coerce")
    if getattr(convertidas.dt, "tz", None) is not None:
        convertidas = convertidas.dt.tz_localize(None)
    return convertidas.dt.normalize()


def parse_numero_banxico(valores: pd.Series) -> pd.Series:
    """Convierte textos del SIE a float: "N/E" y vacíos -> NaN, quita comas de miles."""
    texto = valores.astype("string").str.strip()
    texto = texto.mask(texto.str.upper().isin(["N/E", "NE", "", "NAN", "NONE", "NULL"]))
    texto = texto.str.replace(",", "", regex=False)
    return pd.to_numeric(texto, errors="coerce").astype("float64")


def clean_market(
    raw: pd.DataFrame, descartar_volumen_cero: bool = False
) -> tuple[pd.DataFrame, dict]:
    """Limpia precios diarios de yfinance. Devuelve (datos, reporte).

    Con `descartar_volumen_cero` (acciones) se quitan los días sin operación (volumen 0);
    sus fechas quedan en `reporte["fechas_sin_operacion"]`.
    """
    df = raw.copy()
    columnas = [c for c in COLUMNAS_PRECIO if c in df.columns]
    nulos_antes = int(df[columnas].isna().sum().sum())
    df["fecha"] = _normalizar_fechas(df["fecha"])
    df = df.dropna(subset=["fecha"]).sort_values("fecha")
    n = len(df)
    df = df.drop_duplicates(subset="fecha", keep="last")
    duplicados = n - len(df)

    for col in columnas:
        df[col] = pd.to_numeric(df[col], errors="coerce").astype("float64")
    df.loc[df["close"] <= 0, "close"] = np.nan
    n = len(df)
    df = df.dropna(subset=["close"])
    descartadas = n - len(df)
    sin_operacion: list[str] = []
    if descartar_volumen_cero and "volume" in df.columns:
        mascara = df["volume"] == 0
        sin_operacion = df.loc[mascara, "fecha"].dt.strftime("%Y-%m-%d").tolist()
        df = df[~mascara]
    for col in ("open", "high", "low"):
        if col in df.columns:
            df[col] = df[col].fillna(df["close"])

    df = df.set_index("fecha")[columnas]
    reporte = {
        "nulos_antes": nulos_antes,
        "nulos_despues": int(df.isna().sum().sum()),
        "duplicados": duplicados,
        "filas_descartadas": descartadas,
        "sin_operacion": len(sin_operacion),
        "fechas_sin_operacion": sin_operacion,
        "tratamiento": "drop filas sin close; open/high/low <- close del día"
        + ("; drop volumen 0 (sin operación)" if descartar_volumen_cero else ""),
    }
    return df, reporte


def _clean_macro(df: pd.DataFrame, nombre: str, nulos_antes: int) -> tuple[pd.Series, dict]:
    """Paso común para series macro ya con columnas `fecha` (datetime) y `valor` (float)."""
    df = df.dropna(subset=["fecha"]).sort_values("fecha")
    n = len(df)
    df = df.drop_duplicates(subset="fecha", keep="last")
    duplicados = n - len(df)

    minimo, maximo = RANGOS_VALIDOS.get(nombre, (-np.inf, np.inf))
    fuera_rango = int(((df["valor"] < minimo) | (df["valor"] > maximo)).sum())
    df.loc[(df["valor"] < minimo) | (df["valor"] > maximo), "valor"] = np.nan
    n = len(df)
    df = df.dropna(subset=["valor"])
    serie = df.set_index("fecha")["valor"].rename(nombre)
    reporte = {
        "nulos_antes": nulos_antes,
        "nulos_despues": int(serie.isna().sum()),
        "duplicados": duplicados,
        "filas_descartadas": n - len(df),
        "fuera_de_rango": fuera_rango,
        "tratamiento": "drop N/E y fuera de rango; luego as-of solo hacia adelante",
    }
    return serie, reporte


def clean_banxico(raw: pd.DataFrame, nombre: str) -> tuple[pd.Series, dict]:
    """Limpia una serie cruda del SIE (fecha dd/mm/yyyy, dato texto)."""
    df = pd.DataFrame(
        {
            "fecha": _normalizar_fechas(raw["fecha"], formato="%d/%m/%Y"),
            "valor": parse_numero_banxico(raw["dato"]),
        }
    )
    return _clean_macro(df, nombre, int(df["valor"].isna().sum()))


def clean_fred(raw: pd.DataFrame, nombre: str) -> tuple[pd.Series, dict]:
    """Limpia una serie cruda de FRED (fecha, valor)."""
    df = pd.DataFrame(
        {
            "fecha": _normalizar_fechas(raw["fecha"]),
            "valor": pd.to_numeric(raw["valor"], errors="coerce").astype("float64"),
        }
    )
    return _clean_macro(df, nombre, int(df["valor"].isna().sum()))


def flag_outliers(
    serie: pd.Series, ventana: int = 252, k: float = 5.0
) -> tuple[pd.Series, pd.Series]:
    """Marca atípicos y devuelve una versión winsorizada, usando solo información pasada.

    Regla: |x_t - mediana_{t-ventana..t-1}| > k * 1.4826 * MAD_{t-ventana..t-1}.
    La versión winsorizada recorta x_t a [mediana ± k·σ_MAD] de la ventana pasada.
    Requiere al menos media ventana de historia; antes de eso no marca ni recorta.
    """
    minimo = max(ventana // 2, 20)
    pasado = serie.shift(1)
    mediana = pasado.rolling(ventana, min_periods=minimo).median()
    mad = (pasado - mediana).abs().rolling(ventana, min_periods=minimo).median()
    escala = k * 1.4826 * mad
    inferior, superior = mediana - escala, mediana + escala
    es_atipico = ((serie < inferior) | (serie > superior)).fillna(False).astype(bool)
    winsor = serie.clip(lower=inferior, upper=superior)
    winsor = winsor.where(inferior.notna(), serie)
    return es_atipico, winsor
