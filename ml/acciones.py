"""Acciones individuales (MSFT, NVDA, WALMEX.MX): datos, purga, baseline y contexto de simulación.

Reglas (ADR-008 y `vault/04-Datos/Sesgo-de-supervivencia.md`):
- Las acciones NO se mezclan con los índices: el modelo de índices (v1/v2) no cambia.
- Formato largo apilado de las acciones con un indicador one-hot por acción
  (`accion_MSFT`, `accion_NVDA`, `accion_WALMEXMX`).
- Cada acción tiene su propio calendario (WALMEX.MX cotiza en la BMV, con feriados
  distintos). Los folds y la partición se arman sobre la unión de fechas, y además se
  aplica una **purga exacta por fila**: una fila de train solo se usa si su target
  (t + 252 sesiones de SU calendario) se realizó antes del inicio de la validación o del
  test. Así ningún target de train se traslapa con el periodo evaluado.
- Baseline propio de cada acción: cuantiles históricos expansivos de sus targets
  realizados (posiciones <= t - 252 de su propio calendario).
- WALMEX.MX está en MXN; MSFT y NVDA en USD. Precios ajustados (yfinance `auto_adjust`).
"""

import logging
import re
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from core.config import Settings
from ml.baseline import BaselineHistorico, nombre_cuantil
from ml.data import (
    COLUMNA_INDICADOR,
    columnas_conjunto,
    folds_por_fecha,
    separar_train_test_periodo,
)
from ml.montecarlo import ContextoAcciones

logger = logging.getLogger(__name__)

PREFIJO_ACCION = "accion_"
COLUMNA_FIN_TARGET = "fin_target"
ALTERNATIVA_MODELO = "modelo"
ALTERNATIVA_BASELINE = "baseline"


def indicador_accion(ticker: str) -> str:
    """Nombre de la columna one-hot de una acción ('WALMEX.MX' -> 'accion_WALMEXMX')."""
    return PREFIJO_ACCION + (re.sub(r"[^A-Za-z0-9_]", "", ticker) or "x")


def agregar_indicadores_acciones(df: pd.DataFrame, acciones: list[str]) -> pd.DataFrame:
    """Agrega una columna 0/1 por acción según la columna `ticker`."""
    out = df.copy()
    for t in acciones:
        out[indicador_accion(t)] = (out["ticker"] == t).astype("int8")
    return out


def columnas_acciones(df: pd.DataFrame, settings: Settings) -> list[str]:
    """Variables X del modelo apilado: conjunto base (B) + técnicas + indicadores de acción.

    No usa `indice_ixic` (es propio del modelo de índices). Las técnicas que falten en
    `df` se omiten con aviso.
    """
    base = columnas_conjunto(df, settings.ml_acciones_conjunto_base, settings)
    cols = [c for c in base if c != COLUMNA_INDICADOR]
    faltan = [c for c in settings.ml_technical_features if c not in df.columns]
    if faltan:
        logger.warning("Variables técnicas ausentes (se omiten): %s", faltan)
    cols += [c for c in settings.ml_technical_features if c in df.columns and c not in cols]
    cols += [indicador_accion(t) for t in settings.yf_acciones]
    return cols


def preparar_dataset_acciones(
    df: pd.DataFrame, columnas: list[str], settings: Settings, target: str | None = None
) -> pd.DataFrame:
    """Filas de las acciones con X y target completos, más `fin_target` (fecha de realización).

    `fin_target` es la fecha t + h en el calendario propio de la acción (h =
    `ml_horizon_days`); se calcula ANTES de quitar filas incompletas.
    """
    target = target or settings.ml_target
    h = settings.ml_horizon_days
    partes = []
    for _, g in df[df["ticker"].isin(settings.yf_acciones)].groupby("ticker", sort=False):
        g = g.sort_index().copy()
        g[COLUMNA_FIN_TARGET] = pd.Series(g.index, index=g.index).shift(-h)
        partes.append(g)
    if not partes:
        raise ValueError("No hay filas de acciones en los datos (corre el ETL).")
    base = agregar_indicadores_acciones(pd.concat(partes), settings.yf_acciones)
    base = base[["ticker", *columnas, target, COLUMNA_FIN_TARGET]].dropna(
        subset=[*columnas, target]
    )
    base.index.name = "fecha"
    base = base.reset_index().sort_values(["fecha", "ticker"], kind="stable")
    for c in columnas:
        if base[c].dtype == bool:
            base[c] = base[c].astype("int8")
    return base.reset_index(drop=True)


def separar_train_test_acciones(
    datos: pd.DataFrame, settings: Settings
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Train y test con el periodo fijo de test, purga de 252 fechas y purga exacta por fila."""
    ini = pd.Timestamp(settings.ml_acciones_test_inicio)
    fechas_tr, fechas_te = separar_train_test_periodo(
        datos["fecha"],
        settings.ml_acciones_test_inicio,
        settings.ml_acciones_test_fin,
        settings.ml_purge_days,
    )
    m_tr = datos["fecha"].isin(fechas_tr) & (datos[COLUMNA_FIN_TARGET] < ini)
    m_te = datos["fecha"].isin(fechas_te)
    return datos[m_tr].reset_index(drop=True), datos[m_te].reset_index(drop=True)


def folds_purgados(
    tr: pd.DataFrame, n_splits: int, gap: int, test_size: int | None
) -> list[tuple[np.ndarray, np.ndarray]]:
    """Folds walk-forward por fecha única (gap) y purga exacta (fin_target < inicio de val.)."""
    fin = tr[COLUMNA_FIN_TARGET].to_numpy()
    fechas = tr["fecha"].to_numpy()
    salida = []
    for i_tr, i_va in folds_por_fecha(tr["fecha"], n_splits, gap, test_size):
        inicio_va = fechas[i_va].min()
        salida.append((i_tr[fin[i_tr] < inicio_va], i_va))
    return salida


def baseline_acciones(df: pd.DataFrame, settings: Settings) -> BaselineHistorico:
    """Baseline de cuantiles históricos expansivos de cada acción (serie completa del target)."""
    acciones = df[df["ticker"].isin(settings.yf_acciones)]
    return BaselineHistorico(
        settings.ml_quantiles,
        settings.ml_horizon_days,
        settings.ml_baseline_window,
        settings.ml_baseline_min_obs,
    ).fit(acciones, settings.ml_target)


def ultima_fila_accion(
    df: pd.DataFrame, ticker: str, columnas: list[str], settings: Settings
) -> tuple[pd.Timestamp, pd.DataFrame]:
    """Última fecha con todas las X completas de una acción (condiciones actuales)."""
    base = agregar_indicadores_acciones(df[df["ticker"] == ticker], settings.yf_acciones)
    completas = base[columnas].dropna()
    if completas.empty:
        raise ValueError(f"No hay filas completas de variables para {ticker}")
    fila = completas.iloc[[-1]].copy()
    for c in columnas:
        if fila[c].dtype == bool:
            fila[c] = fila[c].astype("int8")
    return pd.Timestamp(fila.index[-1]), fila.reset_index(drop=True)


def construir_contexto_acciones(
    modelos: dict | None,
    baseline: BaselineHistorico,
    variables: list[str],
    alternativas: dict[str, str],
    df: pd.DataFrame,
    settings: Settings,
    version: str | None = None,
) -> ContextoAcciones:
    """Cuantiles del año 1 (alternativa elegida) y del baseline propio para cada acción."""
    from ml.quantile import predecir_ordenado

    alphas = settings.ml_quantiles
    q1, qb, fechas, alts = {}, {}, {}, {}
    for t in settings.yf_acciones:
        if t not in baseline.series:
            logger.warning("Sin baseline para %s; la acción no estará disponible.", t)
            continue
        qb[t] = baseline.cuantiles_actuales(t)
        alt = alternativas.get(t, ALTERNATIVA_BASELINE)
        if alt == ALTERNATIVA_MODELO and modelos:
            fecha, fila = ultima_fila_accion(df, t, variables, settings)
            pred = predecir_ordenado(modelos, fila[variables]).iloc[0]
            q1[t] = {k: float(v) for k, v in pred.items()}
        else:
            alt = ALTERNATIVA_BASELINE
            q1[t] = dict(qb[t])
            fecha = pd.Timestamp(df[df["ticker"] == t].index.max())
        fechas[t] = fecha.date().isoformat()
        alts[t] = alt
    return ContextoAcciones(
        cuantiles_anio1=q1,
        cuantiles_base=qb,
        alternativas=alts,
        fechas_condiciones=fechas,
        monedas={t: settings.moneda_ticker(t) for t in q1},
        alpha_bajo=min(alphas),
        alpha_alto=max(alphas),
        version=version,
    )


def cargar_contexto_acciones(
    settings: Settings, df: pd.DataFrame, version: str | None = None
) -> ContextoAcciones:
    """Carga `models/<model_version_acciones_produccion>/` (o `version`) y arma el contexto.

    Lanza FileNotFoundError si la versión no existe.
    """
    from ml.registry import cargar_artefactos, directorio_version

    version = version or settings.model_version_acciones_produccion
    art = cargar_artefactos(directorio_version(settings, version))
    meta = art["metadata"]
    alternativas = dict(meta["alternativa_por_accion"])
    modelos = None
    if ALTERNATIVA_MODELO in alternativas.values():
        modelos = {a: art[f"p{round(a * 100)}"] for a in settings.ml_quantiles}
    return construir_contexto_acciones(
        modelos,
        art["baseline"],
        list(meta.get("variables") or []),
        alternativas,
        df,
        settings,
        str(meta.get("version", version)),
    )


def cargar_kmeans_acciones(settings: Settings, version: str | None = None) -> dict[str, Any]:
    """K-Means con acciones: modelo, perfiles por instrumento y métricas por k (para la API)."""
    import joblib

    from ml.registry import directorio_version

    carpeta = Path(
        directorio_version(settings, version or settings.model_version_acciones_produccion)
    )
    if not (carpeta / "kmeans.joblib").exists():
        raise FileNotFoundError(f"No hay K-Means con acciones en {carpeta}")
    return {
        "modelo": joblib.load(carpeta / "kmeans.joblib"),
        "perfiles": pd.read_csv(carpeta / "perfiles_riesgo.csv"),
        "metricas_por_k": pd.read_csv(carpeta / "kmeans_metricas.csv"),
    }


def nombres_cuantiles(settings: Settings) -> list[str]:
    """['q10', 'q50', 'q90'] según `ml_quantiles`."""
    return [nombre_cuantil(a) for a in settings.ml_quantiles]
