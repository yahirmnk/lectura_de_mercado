"""Backtest de una estrategia cuantitativa mensual basada en el P10 predicho (Mejora 3).

Uso: `uv run python -m ml.estrategia`  ->  `models/<estrategia_version>/`

Regla: en cada fin de mes t, si el P10 predicho del rendimiento a h días (1m = 21, 3m = 63)
supera un umbral, el mes t -> t+1 se invierte en el índice; si no, en CETES 28.

Supuestos y reglas (ADR-008):
1. Predicciones fuera de muestra: LightGBM cuantílico (alpha = 0.1) con hiperparámetros
   FIJOS, walk-forward expansivo reentrenado cada `estrategia_reentreno_meses`. El modelo
   que decide en t solo usa filas cuyo target ya se realizó en t (fecha s + h <= t).
2. Rendimientos mensuales de cierre a cierre (último día hábil del mes). CETES: tasa
   vigente en t (último dato <= t) prorrateada: tasa / 100 * días naturales / 360.
3. Caso principal en MXN: (1 + r_usd) * FIX(t+1) / FIX(t) - 1. Sensibilidad en USD: índice
   en USD y CETES en MXN sin convertir (aproximación). ^GSPC/^IXIC son índices de PRECIO
   (sin dividendos): penaliza por igual a comprar-y-mantener y a la estrategia invertida.
4. Costo `estrategia_costo` por operación (cada cambio índice <-> CETES; la entrada
   inicial cuenta como operación). Se parte de CETES al inicio de cada periodo.
5. Horizonte y umbral se eligen SOLO con validación (Sharpe MXN suavizado y penalizado por
   exceso de operaciones). El test se evalúa UNA vez con todo congelado.

Este módulo no usa S3 ni `ml.registry` (escribe con pandas/json directamente).
"""

import json
import logging
import math
import platform
import time
from datetime import date, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from core.config import Settings, get_settings
from ml.data import agregar_derivadas, cargar_features, columnas_corto, preparar_dataset
from ml.quantile import crear_modelo

logger = logging.getLogger("ml.estrategia")

MESES_ANIO = 12
PERIODOS = ("validacion", "test")
MONEDAS = ("MXN", "USD")
SERIES_ESTRATEGIA = ("estrategia", "comprar_mantener", "cetes")

NOTA_ADR008 = (
    "ADR-008: el periodo 2022-11-25 -> 2025-11-25 ya se había usado como test. Horizonte, "
    "umbral, conjunto de variables e hiperparámetros (fijos, sin Optuna) se decidieron sin "
    "mirar ese periodo: horizonte y umbral solo con el Sharpe MXN de validación "
    "(2004-12 -> 2022-08). El test se evaluó una sola vez con la configuración congelada y "
    "se reporta tal cual."
)

SUPUESTOS = {
    "rebalanceo": "mensual, al cierre del último día hábil de cada mes del índice; la "
    "decisión tomada con la información de t se aplica al mes t -> t+1",
    "senal": "invertido en el índice si expm1(P10 log predicho) > umbral; si no, CETES 28",
    "horizonte_3m": "con h = 3m la señal también se evalúa cada mes (P10 a 63 días)",
    "predicciones": "walk-forward expansivo; el modelo de t solo usa filas con target "
    "realizado en o antes de t (purga = h); reentrenamiento cada 12 meses",
    "cetes": "tasa CETES 28 vigente en t (último dato <= t) * días naturales / 360",
    "moneda_mxn": "caso principal: rendimiento del índice convertido con el FIX de t y de "
    "t+1 (último dato <= fecha); CETES en MXN",
    "moneda_usd": "sensibilidad: índice en USD y CETES en MXN sin convertir (aproximación: "
    "mezcla monedas cuando la estrategia está en CETES)",
    "indice_precio": "^GSPC e ^IXIC son índices de precio (sin dividendos, ~1.5-2 % anual "
    "en el S&P 500): penaliza igual a comprar-y-mantener y a la estrategia cuando está "
    "invertida; la estrategia queda relativamente favorecida al estar en CETES",
    "costos": "0.1 % por operación (cada cambio índice <-> CETES, incluida la entrada "
    "inicial); sin impuestos ni diferencial cambiario de compra/venta",
    "inicio_periodo": "cada periodo empieza en CETES; comprar-y-mantener paga una entrada",
    "sharpe": "media / desviación estándar del exceso mensual sobre CETES * sqrt(12)",
}


# ------------------------------------------------------------------ utilidades
def a_json(valor: Any) -> Any:
    """Convierte tipos de numpy/pandas/fechas a tipos serializables en JSON (NaN -> None)."""
    if isinstance(valor, dict):
        return {str(k): a_json(v) for k, v in valor.items()}
    if isinstance(valor, list | tuple):
        return [a_json(v) for v in valor]
    if isinstance(valor, np.bool_ | bool):
        return bool(valor)
    if isinstance(valor, np.integer):
        return int(valor)
    if isinstance(valor, np.floating | float):
        valor = float(valor)
        return None if math.isnan(valor) or math.isinf(valor) else valor
    if isinstance(valor, pd.Timestamp | datetime | date):
        return valor.date().isoformat() if isinstance(valor, pd.Timestamp) else valor.isoformat()
    if isinstance(valor, pd.DataFrame):
        return a_json(valor.to_dict(orient="records"))
    if isinstance(valor, pd.Series):
        return a_json(valor.to_dict())
    if isinstance(valor, np.ndarray):
        return a_json(valor.tolist())
    return valor


def nombre_serie(ticker: str) -> str:
    """Nombre del archivo de `data/processed/series/` de un ticker ('^GSPC' -> 'GSPC')."""
    return ticker.replace("^", "").replace(".", "")


def directorio_estrategia(settings: Settings) -> Path:
    """Ruta local `models/<estrategia_version>/`."""
    return Path(settings.models_dir) / settings.estrategia_version


# ------------------------------------------------------------------ calendario y rendimientos
def fechas_rebalanceo(fechas: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Último día hábil de cada mes. El último mes de la serie se descarta (puede estar
    incompleto y su "fin de mes" no sería real)."""
    f = pd.DatetimeIndex(sorted(pd.unique(pd.DatetimeIndex(fechas))))
    s = pd.Series(f, index=f)
    ultimas = s.groupby(f.to_period("M")).max()
    return pd.DatetimeIndex(ultimas.iloc[:-1].to_numpy())


def valor_vigente(serie: pd.Series, fechas: pd.DatetimeIndex) -> np.ndarray:
    """Último valor disponible en o antes de cada fecha (as-of, sin mirar al futuro)."""
    s = serie.dropna().sort_index()
    s.index = pd.DatetimeIndex(s.index).astype("datetime64[ns]")
    return s.reindex(s.index.union(fechas)).ffill().reindex(fechas).to_numpy(dtype=float)


def convertir_a_mxn(ret_usd: np.ndarray, fix_t: np.ndarray, fix_t1: np.ndarray) -> np.ndarray:
    """Rendimiento en MXN de un activo en USD: (1 + r_usd) * FIX(t+1) / FIX(t) - 1."""
    return (1.0 + np.asarray(ret_usd)) * np.asarray(fix_t1) / np.asarray(fix_t) - 1.0


def rendimientos_mensuales(
    close: pd.Series, fix: pd.Series, cetes: pd.Series, fechas: pd.DatetimeIndex
) -> pd.DataFrame:
    """Rendimientos del mes t -> t+1 para cada fecha de rebalanceo t (índice = t).

    Columnas: fecha_fin, ret_usd, fix_t, fix_t1, ret_mxn, tasa_cetes, dias, ret_cetes.
    """
    fechas = pd.DatetimeIndex(fechas).astype("datetime64[ns]")
    precio = valor_vigente(close, fechas)
    fx = valor_vigente(fix, fechas)
    tasa = valor_vigente(cetes, fechas)
    out = pd.DataFrame(index=pd.DatetimeIndex(fechas[:-1], name="fecha"))
    out["fecha_fin"] = fechas[1:]
    out["ret_usd"] = precio[1:] / precio[:-1] - 1.0
    out["fix_t"], out["fix_t1"] = fx[:-1], fx[1:]
    out["ret_mxn"] = convertir_a_mxn(out["ret_usd"], out["fix_t"], out["fix_t1"])
    out["tasa_cetes"] = tasa[:-1]
    out["dias"] = (fechas[1:] - fechas[:-1]).days.astype(int)
    out["ret_cetes"] = out["tasa_cetes"] / 100.0 * out["dias"] / 360.0
    return out


def asignar_periodo(rend: pd.DataFrame, settings: Settings) -> pd.Series:
    """'validacion', 'test' u 'otro' según que el mes t -> t+1 caiga completo en el periodo."""
    ini, fin = rend.index, pd.DatetimeIndex(rend["fecha_fin"])
    periodo = pd.Series("otro", index=rend.index)
    val = (ini >= pd.Timestamp(settings.estrategia_validacion_inicio)) & (
        fin <= pd.Timestamp(settings.estrategia_validacion_fin)
    )
    tst = (ini >= pd.Timestamp(settings.estrategia_test_inicio)) & (
        fin <= pd.Timestamp(settings.estrategia_test_fin)
    )
    periodo[val] = "validacion"
    periodo[tst] = "test"
    return periodo


# ------------------------------------------------------------------ predicciones OOS
def fecha_realizacion(df: pd.DataFrame, h: int) -> pd.Series:
    """Fecha en que se realiza el target a h filas de cada fila (por ticker): fecha s + h.

    Devuelve una serie con MultiIndex (fecha, ticker); NaT si el target no se ha realizado.
    """
    partes = []
    for ticker, g in df.groupby("ticker", sort=False):
        idx = pd.DatetimeIndex(g.index).astype("datetime64[ns]")
        orden = np.argsort(idx.values, kind="stable")
        idx = idx[orden]
        real = pd.Series(idx, index=idx).shift(-h)
        partes.append(
            pd.Series(
                real.to_numpy(),
                index=pd.MultiIndex.from_arrays(
                    [idx, [ticker] * len(idx)], names=["fecha", "ticker"]
                ),
            )
        )
    return pd.concat(partes)


def predicciones_oos(
    df: pd.DataFrame,
    columnas: list[str],
    target: str,
    h: int,
    fechas_decision: pd.DatetimeIndex,
    tickers: list[str],
    settings: Settings,
    params: dict | None = None,
    reentreno_meses: int | None = None,
) -> pd.DataFrame:
    """P10 fuera de muestra en cada fecha de decisión (walk-forward expansivo).

    Cada `reentreno_meses` fechas de decisión se reentrena con las filas de los índices
    de entrenamiento cuyo target se realizó en o antes de esa fecha (fecha s + h <= corte);
    ese modelo predice las decisiones hasta el siguiente reentrenamiento (todas >= corte).
    Devuelve: fecha, ticker, p10_log, p10, fecha_modelo, max_realizacion_train,
    max_fecha_train, n_train.
    """
    params = dict(params if params is not None else settings.estrategia_hiperparametros)
    paso = int(reentreno_meses or settings.estrategia_reentreno_meses)
    alpha = settings.estrategia_alpha
    fechas_decision = pd.DatetimeIndex(sorted(fechas_decision)).astype("datetime64[ns]")

    base = df[df["ticker"].isin(settings.ml_train_tickers)]
    realiza = fecha_realizacion(base, h).rename("_realiza")
    datos = preparar_dataset(df, columnas, settings, target=target)
    datos["fecha"] = pd.DatetimeIndex(datos["fecha"]).astype("datetime64[ns]")
    datos = datos.join(realiza, on=["fecha", "ticker"])

    candidatos = []
    for tk in tickers:
        g = agregar_derivadas(df[df["ticker"] == tk], columnas)
        g.index = pd.DatetimeIndex(g.index).astype("datetime64[ns]")
        x = g.loc[g.index.isin(fechas_decision), columnas].dropna()
        for c in columnas:
            if x[c].dtype == bool:
                x[c] = x[c].astype("int8")
        candidatos.append(x.assign(ticker=tk))
    X_pred = pd.concat(candidatos).rename_axis("fecha").reset_index()

    filas = []
    for i in range(0, len(fechas_decision), paso):
        corte = fechas_decision[i]
        bloque = fechas_decision[i : i + paso]
        mask = datos["_realiza"].notna() & (datos["_realiza"] <= corte)
        tr = datos[mask]
        objetivo = X_pred[X_pred["fecha"].isin(bloque)]
        if len(tr) < settings.estrategia_min_filas_train or objetivo.empty:
            continue
        modelo = crear_modelo(params, alpha, settings.ml_seed, settings.ml_n_jobs)
        modelo.fit(tr[columnas], tr[target])
        p = modelo.predict(objetivo[columnas])
        filas.append(
            pd.DataFrame(
                {
                    "fecha": objetivo["fecha"].to_numpy(),
                    "ticker": objetivo["ticker"].to_numpy(),
                    "p10_log": p,
                    "p10": np.expm1(p),
                    "fecha_modelo": corte,
                    "max_realizacion_train": tr["_realiza"].max(),
                    "max_fecha_train": tr["fecha"].max(),
                    "n_train": len(tr),
                }
            )
        )
    if not filas:
        raise ValueError("No hubo suficientes filas para ningún entrenamiento walk-forward.")
    return pd.concat(filas).sort_values(["ticker", "fecha"]).reset_index(drop=True)


# ------------------------------------------------------------------ simulación y métricas
def simular(
    invertido: pd.Series,
    ret_activo: pd.Series,
    ret_cetes: pd.Series,
    costo: float,
    posicion_inicial: bool = False,
) -> pd.DataFrame:
    """Rendimientos netos mensuales de una regla invertido/CETES con costo por operación.

    Una operación = cambio de posición respecto del mes anterior (la entrada desde la
    posición inicial también cuenta). El costo se descuenta multiplicando por (1 - costo).
    """
    pos = invertido.astype(bool).to_numpy()
    previa = np.concatenate([[bool(posicion_inicial)], pos[:-1]])
    operacion = pos != previa
    bruto = np.where(pos, ret_activo.to_numpy(dtype=float), ret_cetes.to_numpy(dtype=float))
    neto = (1.0 + bruto) * np.where(operacion, 1.0 - costo, 1.0) - 1.0
    return pd.DataFrame(
        {"ret": neto, "invertido": pos, "operacion": operacion}, index=invertido.index
    )


def rendimiento_anualizado(ret: pd.Series | np.ndarray) -> float:
    """(prod(1 + r)) ^ (12 / n) - 1 con rendimientos mensuales."""
    r = np.asarray(ret, dtype=float)
    if len(r) == 0:
        return float("nan")
    return float(np.prod(1.0 + r) ** (MESES_ANIO / len(r)) - 1.0)


def volatilidad_anualizada(ret: pd.Series | np.ndarray) -> float:
    """Desviación estándar mensual (ddof = 1) * sqrt(12)."""
    r = np.asarray(ret, dtype=float)
    return float(np.std(r, ddof=1) * np.sqrt(MESES_ANIO)) if len(r) > 1 else float("nan")


def sharpe(ret: pd.Series | np.ndarray, rf: pd.Series | np.ndarray) -> float:
    """Sharpe anualizado del exceso mensual sobre `rf`; NaN si el exceso no varía."""
    ex = np.asarray(ret, dtype=float) - np.asarray(rf, dtype=float)
    if len(ex) < 2:
        return float("nan")
    sd = float(np.std(ex, ddof=1))
    if sd < 1e-12:
        return float("nan")
    return float(np.mean(ex) / sd * np.sqrt(MESES_ANIO))


def curva_capital(ret: pd.Series, fecha_inicio: pd.Timestamp, base: float = 100.0) -> pd.Series:
    """Curva de capital (base 100): valor inicial en `fecha_inicio` y luego cada fin de mes."""
    valores = base * np.cumprod(1.0 + ret.to_numpy(dtype=float))
    return pd.Series(np.concatenate([[base], valores]), index=[fecha_inicio, *ret.index])


def caida_maxima(curva: pd.Series | np.ndarray) -> float:
    """Caída máxima (negativa) desde el máximo previo de la curva de capital."""
    c = np.asarray(curva, dtype=float)
    return float(np.min(c / np.maximum.accumulate(c) - 1.0))


def metricas_serie(sim: pd.DataFrame, rf: pd.Series) -> dict[str, float | int]:
    """Métricas de una serie simulada (`simular`) contra la tasa libre de riesgo `rf`."""
    r = sim["ret"]
    n = len(r)
    curva = np.concatenate([[1.0], np.cumprod(1.0 + r.to_numpy(dtype=float))])
    ops = int(sim["operacion"].sum())
    return {
        "n_meses": n,
        "rendimiento_anualizado": rendimiento_anualizado(r),
        "volatilidad_anualizada": volatilidad_anualizada(r),
        "sharpe": sharpe(r, rf),
        "caida_maxima": caida_maxima(curva),
        "operaciones": ops,
        "operaciones_por_anio": ops / (n / MESES_ANIO) if n else float("nan"),
        "pct_meses_invertido": float(sim["invertido"].mean()) if n else float("nan"),
        "rendimiento_acumulado": float(curva[-1] - 1.0),
    }


def senal(p10: pd.Series, umbral: float) -> pd.Series:
    """True (invertido) si el P10 simple predicho supera el umbral."""
    return p10 > umbral


# ------------------------------------------------------------------ selección (solo validación)
def rejilla_validacion(
    p10_por_h: dict[str, pd.Series],
    rend: pd.DataFrame,
    umbrales: list[float],
    costo: float,
    columna_ret: str = "ret_mxn",
) -> pd.DataFrame:
    """Sharpe y operaciones de validación por horizonte y umbral.

    `rend` debe traer la columna `periodo`; SOLO se usan los meses 'validacion' (y solo las
    predicciones de esas fechas), así que el test no influye en la rejilla.
    """
    val = rend[rend["periodo"] == "validacion"]
    filas = []
    for h, p10 in p10_por_h.items():
        p = p10.reindex(val.index)
        ok = p.notna()
        v, p = val[ok], p[ok]
        for u in umbrales:
            sim = simular(senal(p, u), v[columna_ret], v["ret_cetes"], costo)
            m = metricas_serie(sim, v["ret_cetes"])
            filas.append({"horizonte": h, "umbral": float(u), **m})
    return pd.DataFrame(filas)


def elegir_configuracion(rejilla: pd.DataFrame, settings: Settings) -> tuple[pd.DataFrame, dict]:
    """Elige horizonte y umbral maximizando el puntaje de validación.

    puntaje = Sharpe suavizado (media móvil centrada de `estrategia_suavizado` umbrales
    vecinos del mismo horizonte; Sharpe indefinido = 0, p. ej. 100 % CETES) -
    `estrategia_penalizacion_operacion` * max(0, operaciones/año - máximo). Empate: el
    primero (horizonte en orden de la rejilla, umbral más bajo).
    """
    r = rejilla.copy()
    r["sharpe_0"] = r["sharpe"].fillna(0.0)
    ventana = max(int(settings.estrategia_suavizado), 1)
    r["sharpe_suavizado"] = r.groupby("horizonte", sort=False)["sharpe_0"].transform(
        lambda s: s.rolling(ventana, center=True, min_periods=1).mean()
    )
    exceso = (r["operaciones_por_anio"] - settings.estrategia_max_operaciones_anio).clip(lower=0)
    r["penalizacion"] = settings.estrategia_penalizacion_operacion * exceso
    r["puntaje"] = r["sharpe_suavizado"] - r["penalizacion"]
    r = r.drop(columns="sharpe_0")
    i = int(np.argmax(r["puntaje"].to_numpy()))
    fila = r.iloc[i]
    return r, {
        "horizonte": str(fila["horizonte"]),
        "umbral": float(fila["umbral"]),
        "puntaje_validacion": float(fila["puntaje"]),
        "sharpe_validacion": float(fila["sharpe"]) if pd.notna(fila["sharpe"]) else None,
    }


# ------------------------------------------------------------------ evaluación de un periodo
def evaluar_periodo(
    p10: pd.Series, rend: pd.DataFrame, umbral: float, costo: float
) -> dict[str, Any]:
    """Estrategia, comprar-y-mantener y CETES en un periodo (MXN y USD): métricas y curvas.

    `rend` ya filtrado al periodo; se usan solo meses con predicción disponible.
    """
    p = p10.reindex(rend.index)
    ok = p.notna()
    rend, p = rend[ok], p[ok]
    if rend.empty:
        raise ValueError("El periodo no tiene meses con predicción.")
    inv = senal(p, umbral)
    siempre = pd.Series(True, index=rend.index)
    nunca = pd.Series(False, index=rend.index)
    fecha0 = rend.index[0]
    rend_fin = rend.set_index("fecha_fin")
    metricas, curvas = {}, {}
    for moneda in MONEDAS:
        col = "ret_mxn" if moneda == "MXN" else "ret_usd"
        sims = {
            "estrategia": simular(inv, rend[col], rend["ret_cetes"], costo),
            "comprar_mantener": simular(siempre, rend[col], rend["ret_cetes"], costo),
            "cetes": simular(nunca, rend[col], rend["ret_cetes"], costo),
        }
        metricas[moneda] = {k: metricas_serie(s, rend["ret_cetes"]) for k, s in sims.items()}
        tabla = pd.DataFrame(
            {k: curva_capital(s["ret"].set_axis(rend_fin.index), fecha0) for k, s in sims.items()}
        )
        tabla["invertido"] = [None, *inv.to_numpy().tolist()]
        curvas[moneda] = tabla
    return {
        "inicio": fecha0.date().isoformat(),
        "fin": pd.Timestamp(rend["fecha_fin"].iloc[-1]).date().isoformat(),
        "n_meses": int(len(rend)),
        "metricas": metricas,
        "curvas": curvas,
    }


# ------------------------------------------------------------------ orquestación
def cargar_series(settings: Settings, tickers: list[str]) -> dict[str, pd.Series]:
    """Cierres de los índices, FIX y CETES 28 desde `data/processed/series/`."""
    carpeta = Path(settings.data_dir) / "processed" / "series"

    def leer(nombre: str, columna: str) -> pd.Series:
        s = pd.read_parquet(carpeta / f"{nombre}.parquet")[columna]
        s.index = pd.DatetimeIndex(s.index).astype("datetime64[ns]")
        return s.sort_index()

    out = {tk: leer(nombre_serie(tk), "close") for tk in tickers}
    out["fix"] = leer("tipo_cambio_fix", "tipo_cambio_fix")
    out["cetes"] = leer("cetes28", "cetes28")
    return out


def ejecutar_estrategia(
    df: pd.DataFrame, series: dict[str, pd.Series], settings: Settings
) -> dict[str, Any]:
    """Predicciones OOS, selección con validación, ÚNICA evaluación en test y artefactos.

    Devuelve {"metadata", "predicciones", "rejillas", "resultados", "version_dir"}.
    """
    inicio = time.perf_counter()
    tickers = list(settings.estrategia_tickers)
    columnas = columnas_corto(df, settings.estrategia_conjunto, settings)
    costo = settings.estrategia_costo

    rends: dict[str, pd.DataFrame] = {}
    for tk in tickers:
        fechas = fechas_rebalanceo(series[tk].index)
        fechas = fechas[fechas >= pd.Timestamp(settings.estrategia_validacion_inicio)]
        r = rendimientos_mensuales(series[tk], series["fix"], series["cetes"], fechas)
        r["periodo"] = asignar_periodo(r, settings)
        rends[tk] = r
    fechas_decision = pd.DatetimeIndex(sorted(set().union(*[set(r.index) for r in rends.values()])))

    preds = {}
    for etq, h in settings.estrategia_horizontes.items():
        t0 = time.perf_counter()
        p = predicciones_oos(
            df, columnas, f"target_ret_{etq}", h, fechas_decision, tickers, settings
        )
        p.insert(0, "horizonte", etq)
        preds[etq] = p
        logger.info("[%s] %d predicciones OOS (%.1f s)", etq, len(p), time.perf_counter() - t0)
    predicciones = pd.concat(preds.values(), ignore_index=True)

    # 1) Selección SOLO con validación, por activo.
    rejillas, elecciones = {}, {}
    for tk in tickers:
        p10_h = {etq: p[p["ticker"] == tk].set_index("fecha")["p10"] for etq, p in preds.items()}
        rej = rejilla_validacion(p10_h, rends[tk], settings.estrategia_umbrales, costo)
        rejillas[tk], elecciones[tk] = elegir_configuracion(rej, settings)
        logger.info("%s elegido por validación: %s", tk, elecciones[tk])

    # 2) Configuración congelada: validación (reporte) y ÚNICA evaluación en test.
    resultados = {}
    for tk in tickers:
        e = elecciones[tk]
        p = preds[e["horizonte"]]
        p10 = p[p["ticker"] == tk].set_index("fecha")["p10"]
        resultados[tk] = {
            per: evaluar_periodo(p10, rends[tk][rends[tk]["periodo"] == per], e["umbral"], costo)
            for per in PERIODOS
        }

    version_dir = directorio_estrategia(settings)
    version_dir.mkdir(parents=True, exist_ok=True)
    per_pred = pd.concat(
        [
            r["periodo"].rename_axis("fecha").reset_index().assign(ticker=tk)
            for tk, r in rends.items()
        ]
    )
    predicciones = predicciones.merge(per_pred, on=["fecha", "ticker"], how="left")
    predicciones["periodo"] = predicciones["periodo"].fillna("otro")
    predicciones.to_parquet(version_dir / "predicciones_oos.parquet", index=False)
    predicciones.to_csv(version_dir / "predicciones_oos.csv", index=False)

    filas_curva = []
    for tk, res in resultados.items():
        for per, rp in res.items():
            for moneda, tabla in rp["curvas"].items():
                t = tabla.rename_axis("fecha").reset_index()
                t.insert(0, "moneda", moneda)
                t.insert(0, "periodo", per)
                t.insert(0, "ticker", tk)
                filas_curva.append(t)
    curvas_df = pd.concat(filas_curva, ignore_index=True)
    curvas_df.to_csv(version_dir / "curvas.csv", index=False)
    curvas_json = {
        tk: {
            per: {m: tabla.rename_axis("fecha").reset_index() for m, tabla in rp["curvas"].items()}
            for per, rp in res.items()
        }
        for tk, res in resultados.items()
    }
    (version_dir / "curvas.json").write_text(
        json.dumps(a_json(curvas_json), ensure_ascii=False, indent=1), encoding="utf-8"
    )
    rejilla_df = pd.concat([r.assign(ticker=tk) for tk, r in rejillas.items()], ignore_index=True)
    rejilla_df.to_csv(version_dir / "rejilla_validacion.csv", index=False)

    principal = tickers[0]
    metadata = {
        "version": settings.estrategia_version,
        "tipo": "backtest",
        "fecha_ejecucion": datetime.now().isoformat(timespec="seconds"),
        "python": platform.python_version(),
        "activo_principal": principal,
        "activos": tickers,
        "configuracion": {
            "conjunto_variables": settings.estrategia_conjunto,
            "definicion_conjunto": settings.ml_corto_conjuntos[settings.estrategia_conjunto],
            "variables": columnas,
            "tickers_entrenamiento": settings.ml_train_tickers,
            "alpha": settings.estrategia_alpha,
            "horizontes_candidatos": settings.estrategia_horizontes,
            "hiperparametros": settings.estrategia_hiperparametros,
            "hiperparametros_origen": "fijos a priori (sin Optuna), modelo pequeño regularizado",
            "reentreno_meses": settings.estrategia_reentreno_meses,
            "min_filas_train": settings.estrategia_min_filas_train,
            "costo_operacion": costo,
            "umbrales": settings.estrategia_umbrales,
            "suavizado": settings.estrategia_suavizado,
            "max_operaciones_anio": settings.estrategia_max_operaciones_anio,
            "penalizacion_operacion": settings.estrategia_penalizacion_operacion,
            "validacion": {
                "inicio": settings.estrategia_validacion_inicio,
                "fin": settings.estrategia_validacion_fin,
            },
            "test": {
                "inicio": settings.estrategia_test_inicio,
                "fin": settings.estrategia_test_fin,
            },
        },
        "criterio_eleccion": (
            "máximo Sharpe MXN de validación suavizado entre umbrales vecinos, menos "
            f"{settings.estrategia_penalizacion_operacion} por cada operación/año por encima de "
            f"{settings.estrategia_max_operaciones_anio}; horizonte y umbral solo con validación"
        ),
        "eleccion": elecciones,
        "rejilla_validacion": {tk: r for tk, r in rejillas.items()},
        "metricas": {
            tk: {
                per: {
                    "inicio": rp["inicio"],
                    "fin": rp["fin"],
                    "n_meses": rp["n_meses"],
                    **rp["metricas"],
                }
                for per, rp in res.items()
            }
            for tk, res in resultados.items()
        },
        "supuestos": SUPUESTOS,
        "nota_adr008": NOTA_ADR008,
        "archivos": {
            "predicciones": "predicciones_oos.parquet / predicciones_oos.csv",
            "curvas": "curvas.json / curvas.csv",
            "rejilla": "rejilla_validacion.csv",
        },
    }
    metadata["conclusion"] = conclusion(metadata)
    metadata["tiempo_s"] = time.perf_counter() - inicio
    (version_dir / "metadata.json").write_text(
        json.dumps(a_json(metadata), ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return {
        "metadata": metadata,
        "predicciones": predicciones,
        "rejillas": rejillas,
        "resultados": resultados,
        "version_dir": version_dir,
    }


_PERIODO_EN = {"validacion": "validation", "test": "test"}


def _comparar(a: float | None, b: float | None, en: bool = False, tol: float = 1e-9) -> str:
    """'gana', 'empata' o 'NO gana' (a contra b; en inglés si `en`); 'n/d' si falta alguno."""
    if a is None or b is None or (isinstance(a, float) and math.isnan(a)):
        return "n/a" if en else "n/d"
    if abs(a - b) <= tol:
        return "ties" if en else "empata"
    if en:
        return "wins" if a > b else "does NOT win"
    return "gana" if a > b else "NO gana"


def conclusion_activo(
    metadata: dict[str, Any], tk: str, moneda: str = "MXN", idioma: str = "es"
) -> str:
    """Conclusión automática y honesta de un activo en `moneda` e `idioma` ('es' | 'en')."""
    en = idioma == "en"
    e = metadata["eleccion"][tk]
    partes = []
    for per in PERIODOS:
        m = metadata["metricas"][tk][per][moneda]
        est, bh = m["estrategia"], m["comprar_mantener"]
        s_e, s_b = est["sharpe"], bh["sharpe"]
        r_e, r_b = est["rendimiento_anualizado"], bh["rendimiento_anualizado"]
        if en:
            texto = (
                f"{_PERIODO_EN.get(per, per)}: strategy {r_e:+.2%} per year "
                f"(Sharpe {_fmt(s_e)}, drawdown {est['caida_maxima']:.1%}, "
                f"{est['operaciones']} trades, "
                f"{est['pct_meses_invertido']:.0%} of months invested) vs buy-and-hold "
                f"{r_b:+.2%} (Sharpe {_fmt(s_b)}, drawdown {bh['caida_maxima']:.1%}): "
                f"{_comparar(r_e, r_b, en)} in return and {_comparar(s_e, s_b, en)} in Sharpe"
            )
            if est["pct_meses_invertido"] == 1.0:
                texto += " (the signal never left the index: identical to buy-and-hold)"
        else:
            texto = (
                f"{per}: estrategia {r_e:+.2%} anual "
                f"(Sharpe {_fmt(s_e)}, caída {est['caida_maxima']:.1%}, "
                f"{est['operaciones']} operaciones, "
                f"{est['pct_meses_invertido']:.0%} de meses invertido) vs comprar-y-mantener "
                f"{r_b:+.2%} (Sharpe {_fmt(s_b)}, caída "
                f"{bh['caida_maxima']:.1%}): "
                f"{_comparar(r_e, r_b)} en "
                f"rendimiento y {_comparar(s_e, s_b)} en Sharpe"
            )
            if est["pct_meses_invertido"] == 1.0:
                texto += " (la señal nunca salió del índice: es idéntica a comprar-y-mantener)"
        partes.append(texto)
    if en:
        nota_moneda = (
            " (approximate: CETES stays in MXN; the main case is MXN)" if moneda != "MXN" else ""
        )
        return (
            f"Horizon {e['horizonte']}, threshold "
            f"P10 > {e['umbral']:+.1%} (chosen on validation; the validation Sharpe is "
            f"optimistic because the threshold was picked there). {moneda}{nota_moneda}. "
            + ". ".join(partes)
            + "."
        )
    nota_moneda = (
        " (aproximado: CETES sigue en MXN; el caso principal es MXN)" if moneda != "MXN" else ""
    )
    return (
        f"Horizonte {e['horizonte']}, umbral P10 > {e['umbral']:+.1%} (elegidos con "
        "validación; el Sharpe de validación es optimista porque ahí se eligió el "
        f"umbral). {moneda}{nota_moneda}. " + ". ".join(partes) + "."
    )


def conclusion(metadata: dict[str, Any]) -> dict[str, str]:
    """Conclusión automática por activo en MXN (la que se guarda en la metadata)."""
    return {tk: conclusion_activo(metadata, tk, "MXN") for tk in metadata["metricas"]}


def _fmt(x: float | None) -> str:
    """Número con 2 decimales o 'n/d'."""
    return "n/d" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:.2f}"


# ------------------------------------------------------------------ API
def cargar_resultados_estrategia(settings: Settings) -> dict[str, Any]:
    """Lee `metadata.json` y `curvas.json` de `models/<estrategia_version>/`.

    Devuelve {"version", "activo_principal", "activos", "eleccion", "metricas", "curvas",
    "supuestos", "conclusion", "nota_adr008", "configuracion", "metadata"}.
    `curvas[ticker][periodo][moneda]` es una lista de {"fecha", "estrategia",
    "comprar_mantener", "cetes", "invertido"} (base 100). Lanza FileNotFoundError si no
    se ha corrido `uv run python -m ml.estrategia`.
    """
    d = directorio_estrategia(settings)
    ruta_meta, ruta_curvas = d / "metadata.json", d / "curvas.json"
    faltan = [str(p) for p in (ruta_meta, ruta_curvas) if not p.exists()]
    if faltan:
        raise FileNotFoundError(
            f"No hay resultados de la estrategia {settings.estrategia_version}: faltan "
            f"{', '.join(faltan)}. Ejecuta `uv run python -m ml.estrategia`."
        )
    metadata = json.loads(ruta_meta.read_text(encoding="utf-8"))
    curvas = json.loads(ruta_curvas.read_text(encoding="utf-8"))
    return {
        "version": metadata["version"],
        "activo_principal": metadata["activo_principal"],
        "activos": metadata["activos"],
        "eleccion": metadata["eleccion"],
        "metricas": metadata["metricas"],
        "curvas": curvas,
        "supuestos": metadata["supuestos"],
        "conclusion": metadata["conclusion"],
        "nota_adr008": metadata["nota_adr008"],
        "configuracion": metadata["configuracion"],
        "metadata": metadata,
    }


# ------------------------------------------------------------------ consola
def _imprimir(salida: dict[str, Any]) -> None:
    """Tabla de métricas de validación y test por activo y moneda."""
    meta = salida["metadata"]
    cols = [
        "rendimiento_anualizado",
        "volatilidad_anualizada",
        "sharpe",
        "caida_maxima",
        "operaciones",
        "pct_meses_invertido",
        "rendimiento_acumulado",
    ]
    for tk, rej in salida["rejillas"].items():
        print(f"\n=== {tk}: rejilla de validación (MXN) ===")
        vista = rej[
            [
                "horizonte",
                "umbral",
                "sharpe",
                "sharpe_suavizado",
                "operaciones",
                "pct_meses_invertido",
                "puntaje",
            ]
        ]
        print(vista.round(3).to_string(index=False))
        print(f"Elegido: {meta['eleccion'][tk]}")
        for per in PERIODOS:
            m = meta["metricas"][tk][per]
            for moneda in MONEDAS:
                tabla = pd.DataFrame({k: m[moneda][k] for k in SERIES_ESTRATEGIA}).T[cols]
                print(
                    f"\n--- {tk} {per} {m['inicio']} -> {m['fin']} "
                    f"({m['n_meses']} meses) {moneda} ---"
                )
                print(tabla.astype(float).round(4).to_string())
    print("\n=== Conclusión ===")
    for tk, c in meta["conclusion"].items():
        print(f"{tk}: {c}")


def main() -> None:
    """Corre el backtest completo y guarda `models/<estrategia_version>/`."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    inicio = time.perf_counter()
    settings = get_settings()
    df = cargar_features(settings)
    series = cargar_series(settings, list(settings.estrategia_tickers))
    salida = ejecutar_estrategia(df, series, settings)
    _imprimir(salida)
    print(f"\nArtefactos en {salida['version_dir'].resolve()}")
    print(f"Tiempo total: {time.perf_counter() - inicio:.0f} s")


if __name__ == "__main__":
    main()
