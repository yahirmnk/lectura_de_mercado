"""Ingeniería de variables sin look-ahead y creación de variables objetivo.

Regla central: toda variable explicativa en la fecha t usa SOLO información publicada
hasta t (inclusive). Las series macro se colocan en su *fecha de disponibilidad*
(fecha de referencia + rezago de publicación) y se alinean al calendario bursátil con
un *as-of backward* (último valor disponible), que equivale a forward-fill solo hacia
adelante. Las columnas con prefijo `target_` SÍ miran al futuro: son las etiquetas del
modelo y nunca deben usarse como variables explicativas.
"""

import numpy as np
import pandas as pd

from core.config import Settings
from etl.clean import flag_outliers

DIAS_ANIO = 252
ETIQUETAS_HORIZONTE: dict[int, str] = {21: "1m", 63: "3m", 126: "6m", 252: "12m"}
PREFIJO_TARGET = "target_"


def etiqueta_horizonte(dias: int) -> str:
    """Convierte un horizonte en días hábiles a etiqueta (21 -> '1m')."""
    return ETIQUETAS_HORIZONTE.get(dias, f"{dias}d")


# ------------------------------------------------------------ mercado
def build_market_features(
    precios: pd.DataFrame, ventana_outlier: int = 252, k_outlier: float = 5.0
) -> pd.DataFrame:
    """Variables de un instrumento a partir de su `close` (solo pasado)."""
    close = precios["close"].astype("float64")
    log_close = np.log(close)
    log_ret = log_close.diff()

    f = pd.DataFrame(index=precios.index)
    f["close"] = close
    f["log_ret_1d"] = log_ret
    atipico, winsor = flag_outliers(log_ret, ventana_outlier, k_outlier)
    f["outlier_ret_1d"] = atipico
    f["log_ret_1d_winsor"] = winsor
    for h in (21, 63, 126, 252):
        f[f"ret_{etiqueta_horizonte(h)}"] = log_close - log_close.shift(h)
    for h in (21, 63, 252):
        f[f"vol_{etiqueta_horizonte(h)}"] = log_ret.rolling(h).std() * np.sqrt(DIAS_ANIO)
    f["drawdown_12m"] = close / close.rolling(252, min_periods=1).max() - 1.0
    f["drawdown_max"] = close / close.cummax() - 1.0
    f["dist_sma50"] = close / close.rolling(50).mean() - 1.0
    f["dist_sma200"] = close / close.rolling(200).mean() - 1.0
    f["momentum_12_1"] = log_close.shift(21) - log_close.shift(252)
    f = pd.concat([f, build_technical_features(close)], axis=1)
    return f


# ------------------------------------------------------------ técnicas (corto plazo)
def rsi_wilder(close: pd.Series, periodo: int = 14) -> pd.Series:
    """RSI de Wilder (0-100) con medias exponenciales de alfa = 1/periodo (solo pasado)."""
    delta = close.astype("float64").diff()
    sube = delta.clip(lower=0.0)
    baja = (-delta).clip(lower=0.0)
    media_sube = sube.ewm(alpha=1.0 / periodo, adjust=False, min_periods=periodo).mean()
    media_baja = baja.ewm(alpha=1.0 / periodo, adjust=False, min_periods=periodo).mean()
    rs = media_sube / media_baja
    rsi = 100.0 - 100.0 / (1.0 + rs)
    # Sin bajas en la ventana el RSI es 100 (rs = inf); sin movimiento, 50.
    rsi = rsi.where(media_baja > 0, 100.0)
    rsi = rsi.where((media_sube > 0) | (media_baja > 0), 50.0)
    return rsi.where(media_sube.notna())


def build_technical_features(close: pd.Series) -> pd.DataFrame:
    """Variables técnicas propias del instrumento para horizontes de 1 y 3 meses.

    Todas usan ventanas que terminan en t (rolling/ewm/shift positivo): sin look-ahead.
    """
    close = close.astype("float64")
    log_close = np.log(close)
    log_ret = log_close.diff()
    ret_1m = log_close - log_close.shift(21)
    vol_1m = log_ret.rolling(21).std() * np.sqrt(DIAS_ANIO)
    vol_12m = log_ret.rolling(252).std() * np.sqrt(DIAS_ANIO)
    f = pd.DataFrame(index=close.index)
    f["ret_1w"] = log_close - log_close.shift(5)
    f["ret_2w"] = log_close - log_close.shift(10)
    f["rsi_14"] = rsi_wilder(close, 14)
    f["dist_sma20"] = close / close.rolling(20).mean() - 1.0
    f["vol_1w"] = log_ret.rolling(5).std() * np.sqrt(DIAS_ANIO)
    f["ratio_vol_1m_12m"] = vol_1m / vol_12m
    media, desv = ret_1m.rolling(252).mean(), ret_1m.rolling(252).std()
    f["z_ret_1m"] = (ret_1m - media) / desv
    return f


def add_cross_index_features(
    tablas: dict[str, pd.DataFrame], pares: dict[str, str], ventana: int = 63
) -> dict[str, pd.DataFrame]:
    """Variables relativas a otra serie: correlación y beta móviles y momentum relativo.

    Entre índices el par es el otro índice (^GSPC <-> ^IXIC); para las acciones es su
    referencia de mercado (`etl_referencia_acciones`, ^GSPC). Cada ticker se calcula de
    forma independiente: agregar pares nuevos no cambia las columnas de los existentes.
    Para cada `ticker -> par` se alinean los log-rendimientos diarios por fecha (solo
    fechas comunes, sin rellenar) y se usan ventanas que terminan en t. Si falta el par,
    las columnas quedan en NaN.
    """
    salida = {k: v.copy() for k, v in tablas.items()}
    for ticker, par in pares.items():
        if ticker not in tablas:
            continue
        propia = tablas[ticker]
        cols = {"corr_63d", "beta_63d", "ret_rel_1m", "ret_rel_3m"}
        if par not in tablas:
            for c in cols:
                salida[ticker][c] = np.nan
            continue
        otra = tablas[par]
        comunes = propia.index.intersection(otra.index)
        lp = np.log(propia.loc[comunes, "close"].astype("float64"))
        lo = np.log(otra.loc[comunes, "close"].astype("float64"))
        rp, ro = lp.diff(), lo.diff()
        cov = rp.rolling(ventana).cov(ro)
        var = ro.rolling(ventana).var()
        nuevas = pd.DataFrame(index=comunes)
        nuevas["corr_63d"] = rp.rolling(ventana).corr(ro)
        nuevas["beta_63d"] = cov / var
        nuevas["ret_rel_1m"] = (lp - lp.shift(21)) - (lo - lo.shift(21))
        nuevas["ret_rel_3m"] = (lp - lp.shift(63)) - (lo - lo.shift(63))
        nuevas = nuevas.reindex(propia.index)
        destino = salida[ticker]
        for c in nuevas.columns:
            destino[c] = nuevas[c].to_numpy()
        # Mantiene los targets al final de la tabla.
        targets = [c for c in destino.columns if c.startswith(PREFIJO_TARGET)]
        salida[ticker] = destino[[c for c in destino.columns if c not in targets] + targets]
    return salida


def pares_cruzados(settings: Settings) -> dict[str, str]:
    """Pares para `add_cross_index_features`: índices entre sí y acciones contra referencia."""
    return {**settings.etl_pares_cruzados, **settings.etl_referencia_acciones}


def build_targets(close: pd.Series, horizontes: list[int]) -> pd.DataFrame:
    """Rendimientos log FUTUROS: target_ret_<h>(t) = ln(close[t+h] / close[t]).

    Las últimas `h` filas quedan en NaN porque su futuro aún no existe.
    """
    log_close = np.log(close.astype("float64"))
    return pd.DataFrame(
        {
            f"{PREFIJO_TARGET}ret_{etiqueta_horizonte(h)}": log_close.shift(-h) - log_close
            for h in horizontes
        },
        index=close.index,
    )


# ------------------------------------------------------------ macro
def _disponible_mensual(serie: pd.Series, rezago_dias: int) -> pd.Series:
    """Reubica una serie mensual en su fecha de publicación: fin de mes + rezago."""
    fechas = serie.index.to_period("M").to_timestamp(how="end").normalize()
    return pd.Series(serie.to_numpy(), index=fechas + pd.Timedelta(days=rezago_dias))


def _disponible_diaria(serie: pd.Series, rezago_bdias: int) -> pd.Series:
    """Reubica una serie diaria/semanal desplazándola `rezago_bdias` días hábiles."""
    if rezago_bdias <= 0:
        return serie.copy()
    return pd.Series(serie.to_numpy(), index=serie.index + pd.offsets.BDay(rezago_bdias))


def build_macro_disponible(
    macro: dict[str, pd.Series], vix: pd.Series | None, settings: Settings
) -> pd.DataFrame:
    """Tabla de variables macro indexada por FECHA DE DISPONIBILIDAD.

    Las transformaciones (inflación anual, cambios del tipo de cambio y del VIX) se
    calculan en el calendario propio de cada serie ANTES de desplazarla, así cada
    valor solo depende de observaciones ya publicadas.
    """
    lags = settings.daily_macro_lag_bdays
    columnas: dict[str, pd.Series] = {}

    if "inpc" in macro:
        inpc = macro["inpc"].sort_index()
        mensual = inpc.groupby(inpc.index.to_period("M")).last()
        mensual = mensual.reindex(pd.period_range(mensual.index.min(), mensual.index.max()))
        mensual.index = mensual.index.to_timestamp()
        tabla = pd.DataFrame(
            {
                "inpc": mensual,
                "inflacion_anual": mensual / mensual.shift(12) - 1.0,
                "inflacion_mensual": mensual / mensual.shift(1) - 1.0,
            }
        ).dropna(subset=["inpc"])
        for col in tabla.columns:
            columnas[col] = _disponible_mensual(tabla[col], settings.inpc_publication_lag_days)

    if "fed_funds" in macro:
        ff = macro["fed_funds"].sort_index()
        columnas["fed_funds"] = _disponible_mensual(ff, settings.fedfunds_publication_lag_days)

    for nombre in ("cetes28", "tasa_objetivo", "us10y"):
        if nombre in macro:
            columnas[nombre] = _disponible_diaria(macro[nombre].sort_index(), lags.get(nombre, 0))

    if "tipo_cambio_fix" in macro:
        fix = macro["tipo_cambio_fix"].sort_index()
        log_fix = np.log(fix)
        lag = lags.get("tipo_cambio_fix", 0)
        columnas["tipo_cambio_fix"] = _disponible_diaria(fix, lag)
        columnas["fix_ret_1m"] = _disponible_diaria(log_fix - log_fix.shift(21), lag)
        columnas["fix_ret_12m"] = _disponible_diaria(log_fix - log_fix.shift(252), lag)

    if vix is not None and not vix.empty:
        v = vix.sort_index().astype("float64")
        lag = lags.get("vix", 0)
        columnas["vix"] = _disponible_diaria(v, lag)
        columnas["vix_cambio_1m"] = _disponible_diaria(np.log(v) - np.log(v.shift(21)), lag)
        media, desv = v.rolling(252).mean(), v.rolling(252).std()
        columnas["vix_z_12m"] = _disponible_diaria((v - media) / desv, lag)

    if not columnas:
        return pd.DataFrame()
    limpias = {
        k: s[~s.index.duplicated(keep="last")].sort_index().dropna() for k, s in columnas.items()
    }
    # Cada columna se rellena solo hacia adelante desde su propia fecha de disponibilidad.
    tabla = pd.concat(limpias, axis=1, sort=True).ffill()
    tabla.index.name = "fecha_disponible"
    return tabla


def align_asof(calendario: pd.DatetimeIndex, tabla: pd.DataFrame) -> pd.DataFrame:
    """Para cada fecha t del calendario toma la última fila de `tabla` con índice <= t."""
    izquierda = pd.DataFrame({"fecha": pd.DatetimeIndex(calendario).astype("datetime64[ns]")})
    derecha = tabla.reset_index()
    derecha.columns = ["fecha_disponible", *tabla.columns]
    derecha["fecha_disponible"] = derecha["fecha_disponible"].astype("datetime64[ns]")
    unido = pd.merge_asof(
        izquierda.sort_values("fecha"),
        derecha.sort_values("fecha_disponible"),
        left_on="fecha",
        right_on="fecha_disponible",
        direction="backward",
    )
    return unido.drop(columns="fecha_disponible").set_index("fecha")


def add_spreads(df: pd.DataFrame) -> pd.DataFrame:
    """Diferenciales de tasas calculados con valores ya alineados en t."""
    out = df.copy()
    if {"cetes28", "inflacion_anual"} <= set(out.columns):
        out["tasa_real_mx"] = out["cetes28"] - 100.0 * out["inflacion_anual"]
    if {"cetes28", "tasa_objetivo"} <= set(out.columns):
        out["spread_cetes_objetivo"] = out["cetes28"] - out["tasa_objetivo"]
    if {"cetes28", "fed_funds"} <= set(out.columns):
        out["spread_mx_us"] = out["cetes28"] - out["fed_funds"]
    if {"us10y", "fed_funds"} <= set(out.columns):
        out["pendiente_us"] = out["us10y"] - out["fed_funds"]
    return out


def build_features(
    precios: pd.DataFrame,
    macro_disponible: pd.DataFrame,
    settings: Settings,
    ticker: str = "",
) -> pd.DataFrame:
    """Tabla final de un instrumento: variables (pasado) + macro as-of + targets (futuro)."""
    mercado = build_market_features(precios, settings.outlier_window, settings.outlier_mad_k)
    if macro_disponible is not None and not macro_disponible.empty:
        macro = align_asof(mercado.index, macro_disponible)
        macro.index = mercado.index
        df = pd.concat([mercado, macro], axis=1)
    else:
        df = mercado
    df = add_spreads(df)
    targets = build_targets(precios["close"], settings.target_horizons)
    df = pd.concat([df, targets], axis=1)
    df.insert(0, "ticker", ticker)
    df.index.name = "fecha"
    return df


def columnas_explicativas(df: pd.DataFrame) -> list[str]:
    """Columnas utilizables como X (excluye `ticker` y todas las `target_*`)."""
    return [c for c in df.columns if c != "ticker" and not c.startswith(PREFIJO_TARGET)]
