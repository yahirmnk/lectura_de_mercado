"""Preparación de datos para el modelo: conjuntos de variables, partición y folds.

Reglas:
- Solo los índices (`ml_train_tickers`) entran al entrenamiento, apilados en formato largo.
- La partición train/test y los folds walk-forward se construyen sobre FECHAS únicas y
  luego se seleccionan las filas; así las dos filas (una por índice) de una misma fecha
  nunca quedan en lados distintos.
- Entre train y test (y entre train y validación) se deja un hueco de 252 fechas para que
  los targets a 12 meses del train no se traslapen con el periodo evaluado.
"""

from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.model_selection import TimeSeriesSplit

from core.config import Settings
from etl.features import columnas_explicativas

COLUMNA_INDICADOR = "indice_ixic"
PREFIJO_INTERACCION = "ixic_x_"


def cargar_features(settings: Settings) -> pd.DataFrame:
    """Lee `features_all.parquet` (formato largo, índice = fecha)."""
    ruta = Path(settings.data_dir) / "processed" / "features_all.parquet"
    df = pd.read_parquet(ruta)
    df.index = pd.DatetimeIndex(df.index).astype("datetime64[ns]")
    df.index.name = "fecha"
    return df


def indice_de_instrumento(instrumento: str, settings: Settings) -> str:
    """Índice cuyas variables se usan para un instrumento (SPY -> ^GSPC)."""
    if instrumento in settings.ml_train_tickers:
        return instrumento
    if instrumento in settings.ml_etf_index_map:
        return settings.ml_etf_index_map[instrumento]
    raise ValueError(f"Instrumento sin índice asociado: {instrumento}")


def agregar_indicador(df: pd.DataFrame) -> pd.DataFrame:
    """Agrega `indice_ixic` (1 si la fila es del Nasdaq, 0 si es del S&P 500)."""
    out = df.copy()
    out[COLUMNA_INDICADOR] = (out["ticker"] == "^IXIC").astype("int8")
    return out


def columnas_conjunto(df: pd.DataFrame, conjunto: str, settings: Settings) -> list[str]:
    """Variables X de un conjunto candidato definido en `settings.ml_featuresets`."""
    if conjunto not in settings.ml_featuresets:
        raise ValueError(f"Conjunto desconocido: {conjunto}")
    excluidas = (
        set(settings.ml_excluded_features)
        | set(settings.ml_featuresets[conjunto])
        | set(settings.ml_technical_features)
    )
    cols = [c for c in columnas_explicativas(df) if c not in excluidas]
    if settings.ml_index_indicator and COLUMNA_INDICADOR not in cols:
        cols.append(COLUMNA_INDICADOR)
    return cols


def columnas_corto(df: pd.DataFrame, conjunto: str, settings: Settings) -> list[str]:
    """Variables X de un conjunto de corto plazo (`settings.ml_corto_conjuntos`).

    Base = un conjunto de 12 m (sin técnicas); extras: "tecnicas" agrega
    `ml_technical_features` presentes en `df`; "interacciones" agrega
    `ixic_x_<v>` = indice_ixic * v para cada v de `ml_corto_interacciones`.
    """
    if conjunto not in settings.ml_corto_conjuntos:
        raise ValueError(f"Conjunto corto desconocido: {conjunto}")
    definicion = settings.ml_corto_conjuntos[conjunto]
    extras = set(definicion.get("extras", []))
    desconocidos = extras - {"tecnicas", "interacciones"}
    if desconocidos:
        raise ValueError(f"Grupos de variables desconocidos: {sorted(desconocidos)}")
    cols = columnas_conjunto(df, definicion["base"], settings)
    if "tecnicas" in extras:
        faltan = [c for c in settings.ml_technical_features if c not in df.columns]
        if faltan:
            raise ValueError(f"Faltan variables técnicas (corre el ETL): {faltan}")
        cols += [c for c in settings.ml_technical_features if c not in cols]
    if "interacciones" in extras:
        cols += [
            f"{PREFIJO_INTERACCION}{v}"
            for v in settings.ml_corto_interacciones
            if v in df.columns and f"{PREFIJO_INTERACCION}{v}" not in cols
        ]
    return cols


def agregar_derivadas(df: pd.DataFrame, columnas: list[str]) -> pd.DataFrame:
    """Agrega `indice_ixic` y las interacciones `ixic_x_<v>` que pida `columnas`."""
    interacciones = [c for c in columnas if c.startswith(PREFIJO_INTERACCION)]
    out = df
    if COLUMNA_INDICADOR in columnas or interacciones:
        out = agregar_indicador(out)
    for c in interacciones:
        v = c[len(PREFIJO_INTERACCION) :]
        out[c] = out[COLUMNA_INDICADOR].astype("float64") * out[v].astype("float64")
    return out


def preparar_dataset(
    df: pd.DataFrame, columnas: list[str], settings: Settings, target: str | None = None
) -> pd.DataFrame:
    """Filas de los índices de entrenamiento con todas las X y el target completos.

    `target` por defecto es `settings.ml_target` (12 m).
    """
    target = target or settings.ml_target
    base = df[df["ticker"].isin(settings.ml_train_tickers)]
    base = agregar_derivadas(base, columnas)
    base = base[["ticker", *columnas, target]].dropna()
    base = base.reset_index().sort_values(["fecha", "ticker"], kind="stable")
    for c in columnas:
        if base[c].dtype == bool:
            base[c] = base[c].astype("int8")
    return base.reset_index(drop=True)


def separar_train_test(
    fechas: pd.Series | pd.DatetimeIndex, test_anios: float, purga: int
) -> tuple[pd.DatetimeIndex, pd.DatetimeIndex]:
    """Fechas únicas de train y test con `purga` fechas de hueco entre ambos.

    Test = fechas en los últimos `test_anios` años (respecto de la última fecha con target).
    Train = fechas cuya posición es < inicio_test - purga, de modo que el target de la
    última fecha de train (t + 252) se realiza antes de que empiece el test.
    """
    unicas = pd.DatetimeIndex(sorted(pd.unique(pd.DatetimeIndex(fechas))))
    inicio = unicas[-1] - pd.DateOffset(days=round(365.25 * test_anios))
    pos_test = int(np.searchsorted(unicas.values, inicio.to_datetime64(), side="left"))
    fin_train = pos_test - purga
    if fin_train <= 0:
        raise ValueError("No quedan fechas de entrenamiento con esa purga y periodo de test.")
    return unicas[:fin_train], unicas[pos_test:]


def separar_train_test_periodo(
    fechas: pd.Series | pd.DatetimeIndex, inicio_test: str, fin_test: str, purga: int
) -> tuple[pd.DatetimeIndex, pd.DatetimeIndex]:
    """Partición con un periodo de test FIJO [inicio_test, fin_test] y `purga` fechas de hueco.

    Train = fechas con posición < pos(inicio_test) - purga: el target (t + purga) de la
    última fecha de train se realiza antes del test. Las fechas posteriores a `fin_test`
    no se usan (ni en train ni en test).
    """
    unicas = pd.DatetimeIndex(sorted(pd.unique(pd.DatetimeIndex(fechas))))
    ini, fin = pd.Timestamp(inicio_test), pd.Timestamp(fin_test)
    pos_test = int(np.searchsorted(unicas.values, ini.to_datetime64(), side="left"))
    fin_train = pos_test - purga
    if fin_train <= 0:
        raise ValueError("No quedan fechas de entrenamiento con esa purga y periodo de test.")
    test = unicas[(unicas >= ini) & (unicas <= fin)]
    if test.empty:
        raise ValueError("El periodo de test no tiene fechas con target.")
    return unicas[:fin_train], test


def folds_por_fecha(
    fechas_filas: pd.Series | pd.DatetimeIndex,
    n_splits: int,
    gap: int,
    test_size: int | None = None,
) -> list[tuple[np.ndarray, np.ndarray]]:
    """Folds walk-forward (TimeSeriesSplit con gap) construidos sobre fechas únicas.

    Devuelve, por fold, los índices POSICIONALES de las filas de train y de validación.
    Con `test_size` fijo, las ventanas de validación caen en las mismas fechas para
    cualquier conjunto cuyas fechas contengan las de otro (comparación justa A vs B).
    """
    fechas_filas = pd.DatetimeIndex(fechas_filas)
    unicas = pd.DatetimeIndex(sorted(pd.unique(fechas_filas)))
    tss = TimeSeriesSplit(n_splits=n_splits, gap=gap, test_size=test_size)
    valores = fechas_filas.values
    folds = []
    for idx_tr, idx_va in tss.split(np.arange(len(unicas))):
        en_tr = np.isin(valores, unicas[idx_tr].values)
        en_va = np.isin(valores, unicas[idx_va].values)
        folds.append((np.flatnonzero(en_tr), np.flatnonzero(en_va)))
    return folds


def ultima_fila_features(
    df: pd.DataFrame, ticker: str, columnas: list[str]
) -> tuple[pd.Timestamp, pd.DataFrame]:
    """Última fecha con todas las X completas de un índice (condiciones actuales)."""
    base = df[df["ticker"] == ticker]
    base = agregar_derivadas(base, columnas)
    completas = base[columnas].dropna()
    if completas.empty:
        raise ValueError(f"No hay filas completas de variables para {ticker}")
    fila = completas.iloc[[-1]].copy()
    for c in columnas:
        if fila[c].dtype == bool:
            fila[c] = fila[c].astype("int8")
    return pd.Timestamp(fila.index[-1]), fila.reset_index(drop=True)
