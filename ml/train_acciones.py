"""Acciones individuales (MSFT, NVDA, WALMEX.MX), horizonte largo_12m (`target_ret_12m`).

Uso: `uv run python -m ml.train_acciones`               (evaluado -> acciones-v1)
     `uv run python -m ml.train_acciones --produccion`  (todos los datos -> acciones-v1-prod)
     `uv run python -m ml.train_acciones --sin-test [--trials N]`  (solo validación)

Solo escribe en `models/` local (no hay subida a la nube en este script).

Reglas (ADR-008, el test 2022-11-25 -> 2025-11-25 ya se usó con el modelo de índices):
1. Alternativas, comparadas SOLO con walk-forward sobre el train (folds por fecha única,
   gap = 252 y purga exacta por fila; ver `ml.acciones`):
   (a) baseline histórico propio de cada acción (cuantiles expansivos de sus targets
       realizados <= t - 252);
   (b) LightGBM cuantílico apilado de las 3 acciones con indicadores one-hot y variables
       del conjunto B + técnicas (Optuna, `ml_acciones_n_trials` por cuantil);
   (c) referencia (no elegible): el modelo de índices servido (v2) aplicado a las
       variables de la acción sin reentrenar (`indice_ixic` = 0).
2. Para CADA acción se elige la alternativa (a) o (b) con menor pinball media de validación.
3. El test se evalúa UNA vez, con la configuración congelada, solo para la alternativa
   elegida de cada acción y el baseline (para comparar).
4. Producción: mismas variables, hiperparámetros y elección, reentrenado con todas las
   filas con target; K-Means reentrenado con índices, ETFs, CETES y las 3 acciones.
"""

import logging
import platform
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from core.config import Settings, get_settings
from ml import clustering
from ml.acciones import (
    ALTERNATIVA_BASELINE,
    ALTERNATIVA_MODELO,
    baseline_acciones,
    columnas_acciones,
    construir_contexto_acciones,
    folds_purgados,
    preparar_dataset_acciones,
    separar_train_test_acciones,
)
from ml.baseline import BaselineHistorico, nombre_cuantil
from ml.data import COLUMNA_INDICADOR, cargar_features
from ml.metrics import metricas_cuantiles, ordenar_cuantiles
from ml.montecarlo import NOTA_SESGO_ACCION, ContextoMC, nota_moneda, simular
from ml.quantile import (
    crear_modelo,
    optimizar_cuantil,
    predecir_ordenado,
    predicciones_cv,
    shap_global,
)
from ml.registry import (
    cargar_artefactos,
    cargar_metadata,
    directorio_version,
    guardar_artefactos,
    guardar_metadata,
)

logger = logging.getLogger("ml.train_acciones")

NOTA_ADR008 = (
    "ADR-008: el periodo de test 2022-11-25 -> 2025-11-25 ya se había usado con el modelo "
    "de índices. La alternativa de cada acción (baseline propio o LightGBM apilado), las "
    "variables y los hiperparámetros se eligieron SOLO con walk-forward sobre el train "
    "(gap = 252 y purga exacta por fila); el test se evaluó una sola vez con la "
    "configuración congelada, solo para la alternativa elegida y el baseline, y se "
    "reporta tal cual."
)
NOTA_SESGO_METADATA = (
    "Sesgo de supervivencia: MSFT, NVDA y WALMEX.MX se eligieron en 2026 sabiendo que son "
    "empresas exitosas; su historia sobreestima el rendimiento y subestima el riesgo de "
    "una acción individual típica (las perdedoras no están en la muestra). Además, una sola "
    "empresa concentra el riesgo. Las acciones no se mezclan con el modelo de índices. "
    "Ver vault/04-Datos/Sesgo-de-supervivencia.md."
)
REFERENCIA = "referencia_indices"


def _rango(fechas: pd.Series | pd.DatetimeIndex) -> dict[str, str | int]:
    """Inicio, fin y número de fechas únicas."""
    f = pd.DatetimeIndex(fechas)
    if f.empty:
        return {"inicio": None, "fin": None, "n_fechas": 0}
    return {
        "inicio": f.min().date().isoformat(),
        "fin": f.max().date().isoformat(),
        "n_fechas": int(f.nunique()),
    }


def _rangos_por_accion(filas: pd.DataFrame) -> dict[str, dict]:
    """Rango de fechas y filas por acción."""
    return {
        str(t): _rango(g["fecha"]) | {"n_filas": int(len(g))}
        for t, g in filas.groupby("ticker", sort=True)
    }


def metricas_por_accion(
    filas: pd.DataFrame, y: np.ndarray, preds: pd.DataFrame, alphas: list[float]
) -> dict[str, dict]:
    """Métricas por acción (y globales); `filas`, `y` y `preds` alineados por posición."""
    y = np.asarray(y, dtype=float)
    preds = preds.reset_index(drop=True)
    tickers = filas["ticker"].to_numpy()
    out = {"global": metricas_cuantiles(y, preds, alphas)}
    for t in sorted(set(tickers)):
        m = tickers == t
        out[str(t)] = metricas_cuantiles(y[m], preds.loc[m], alphas)
    return out


def predicciones_referencia_indices(
    filas: pd.DataFrame, settings: Settings
) -> tuple[pd.DataFrame | None, str | None]:
    """(c) Modelo de índices servido aplicado a las filas de acciones, sin reentrenar.

    Devuelve (predicciones ordenadas, versión) o (None, motivo) si no está disponible.
    """
    version = settings.model_version_produccion
    try:
        art = cargar_artefactos(directorio_version(settings, version))
        modelos = {a: art[f"p{round(a * 100)}"] for a in settings.ml_quantiles}
        variables = list(art["metadata"]["variables"])
    except (FileNotFoundError, KeyError) as exc:
        return None, f"{type(exc).__name__}: {exc}"
    X = filas.copy()
    if COLUMNA_INDICADOR in variables:
        X[COLUMNA_INDICADOR] = 0  # la acción se trata como el S&P 500 (su referencia en el ETL)
    faltan = [c for c in variables if c not in X.columns]
    if faltan:
        return None, f"faltan variables del modelo de índices: {faltan}"
    return predecir_ordenado(modelos, X[variables]).reset_index(drop=True), version


def elegir_alternativas(validacion: dict[str, dict], acciones: list[str]) -> dict[str, str]:
    """Por acción: 'modelo' si su pinball media de validación es menor que la del baseline."""
    eleccion = {}
    for t in acciones:
        v = validacion.get(t)
        if not v or v.get(ALTERNATIVA_MODELO) is None:
            eleccion[t] = ALTERNATIVA_BASELINE
            continue
        pm = v[ALTERNATIVA_MODELO]["pinball_media"]
        pb = v[ALTERNATIVA_BASELINE]["pinball_media"]
        eleccion[t] = ALTERNATIVA_MODELO if pm < pb else ALTERNATIVA_BASELINE
    return eleccion


def validar_alternativas(
    df: pd.DataFrame, settings: Settings, n_trials: int | None = None
) -> dict[str, Any]:
    """Walk-forward de (a), (b) y la referencia (c) en el train; NO toca el test."""
    alphas = settings.ml_quantiles
    target = settings.ml_target
    n_trials = n_trials or settings.ml_acciones_n_trials
    cols = columnas_acciones(df, settings)
    datos = preparar_dataset_acciones(df, cols, settings)
    tr, te = separar_train_test_acciones(datos, settings)
    folds = folds_purgados(tr, settings.ml_cv_splits, settings.ml_cv_gap, settings.ml_cv_test_size)
    baseline = baseline_acciones(df, settings)
    X_tr, y_tr = tr[cols], tr[target]
    logger.info(
        "Acciones: %d variables, train %d filas (%s a %s), %d folds",
        len(cols),
        len(tr),
        tr["fecha"].min().date(),
        tr["fecha"].max().date(),
        len(folds),
    )

    mejores: dict[float, dict] = {}
    oof: dict[float, np.ndarray] = {}
    for a in alphas:
        t0 = time.perf_counter()
        params, valor = optimizar_cuantil(
            X_tr, y_tr, folds, a, n_trials, settings.ml_seed, settings.ml_n_jobs
        )
        oof[a], por_fold = predicciones_cv(
            params, X_tr, y_tr, folds, a, settings.ml_seed, settings.ml_n_jobs
        )
        mejores[a] = {"params": params, "pinball_cv": valor, "pinball_por_fold": por_fold}
        logger.info("  alpha=%.1f pinball CV=%.5f (%.0f s)", a, valor, time.perf_counter() - t0)

    # Mismas filas para todas las alternativas: en validación y con baseline disponible.
    en_val = ~np.isnan(oof[alphas[0]])
    filas_val = tr.loc[en_val].reset_index(drop=True)
    base_val = baseline.predecir_filas(filas_val[["fecha", "ticker"]]).reset_index(drop=True)
    ok = base_val.notna().all(axis=1).to_numpy()
    filas_val, base_val = filas_val[ok].reset_index(drop=True), base_val[ok].reset_index(drop=True)
    nombres = [nombre_cuantil(a) for a in alphas]
    pred_val = pd.DataFrame(
        ordenar_cuantiles(np.column_stack([oof[a][en_val][ok] for a in alphas])), columns=nombres
    )
    y_val = filas_val[target].to_numpy()
    ref_val, ref_info = predicciones_referencia_indices(filas_val, settings)

    m_mod = metricas_por_accion(filas_val, y_val, pred_val, alphas)
    m_base = metricas_por_accion(filas_val, y_val, base_val, alphas)
    m_ref = metricas_por_accion(filas_val, y_val, ref_val, alphas) if ref_val is not None else {}
    validacion = {
        g: {
            ALTERNATIVA_BASELINE: m_base[g],
            ALTERNATIVA_MODELO: m_mod[g],
            REFERENCIA: m_ref.get(g),
        }
        for g in m_mod
    }
    eleccion = elegir_alternativas(validacion, settings.yf_acciones)
    folds_meta = [
        {
            "train": _rango(tr["fecha"].iloc[i_tr]) | {"n_filas": int(len(i_tr))},
            "validacion": _rango(tr["fecha"].iloc[i_va]) | {"n_filas": int(len(i_va))},
            "filas_validacion_por_accion": {
                str(k): int(v) for k, v in tr["ticker"].iloc[i_va].value_counts().items()
            },
        }
        for i_tr, i_va in folds
    ]
    return {
        "variables": cols,
        "datos": datos,
        "train": tr,
        "test": te,
        "folds": folds,
        "folds_meta": folds_meta,
        "baseline": baseline,
        "mejores": mejores,
        "validacion": validacion,
        "referencia": {"version": ref_info} if ref_val is not None else {"error": ref_info},
        "eleccion": eleccion,
    }


def evaluar_test(res: dict[str, Any], settings: Settings) -> dict[str, Any]:
    """ÚNICA evaluación en test (ADR-008): alternativa elegida de cada acción y baseline.

    Si alguna acción eligió el modelo, ajusta P10/P50/P90 con todo el train (mismos
    hiperparámetros) y lo evalúa SOLO en las filas de esas acciones.
    """
    alphas = settings.ml_quantiles
    target = settings.ml_target
    cols, tr, te = res["variables"], res["train"], res["test"]
    base_te = res["baseline"].predecir_filas(te[["fecha", "ticker"]]).reset_index(drop=True)
    ok = base_te.notna().all(axis=1).to_numpy()
    te, base_te = te[ok].reset_index(drop=True), base_te[ok].reset_index(drop=True)
    y_te = te[target].to_numpy()
    con_modelo = [t for t, alt in res["eleccion"].items() if alt == ALTERNATIVA_MODELO]
    modelos = None
    if con_modelo:
        modelos = {
            a: crear_modelo(
                res["mejores"][a]["params"], a, settings.ml_seed, settings.ml_n_jobs
            ).fit(tr[cols], tr[target])
            for a in alphas
        }
    m_base = metricas_por_accion(te, y_te, base_te, alphas)
    metricas: dict[str, dict] = {}
    for t in sorted(te["ticker"].unique()):
        alt = res["eleccion"].get(t, ALTERNATIVA_BASELINE)
        entrada = {"alternativa_elegida": alt, ALTERNATIVA_BASELINE: m_base[t]}
        if alt == ALTERNATIVA_MODELO:
            m = (te["ticker"] == t).to_numpy()
            pred = predecir_ordenado(modelos, te.loc[m, cols])
            entrada[ALTERNATIVA_MODELO] = metricas_cuantiles(y_te[m], pred, alphas)
        metricas[str(t)] = entrada
    return {
        "metricas_test": metricas,
        "modelos": modelos,
        "periodo_test": _rango(te["fecha"]) | {"n_filas": int(len(te))},
        "test_por_accion": _rangos_por_accion(te),
    }


def _shap_csv(modelos: dict | None, X: pd.DataFrame, ruta: Path, settings: Settings):
    """SHAP global del P50 (muestra) a CSV; None si no hay modelo."""
    if not modelos:
        return None
    muestra = X.sample(min(settings.ml_shap_sample, len(X)), random_state=settings.ml_seed)
    tabla = shap_global(modelos[0.5], muestra)
    tabla.to_csv(ruta, index=False)
    return tabla


def _base_metadata(settings: Settings) -> dict[str, Any]:
    """Campos comunes de la metadata de acciones."""
    return {
        "fecha_entrenamiento": datetime.now().isoformat(timespec="seconds"),
        "python": platform.python_version(),
        "horizonte": "largo_12m",
        "target": settings.ml_target,
        "escala_target": "log-rendimiento; simple = exp(x) - 1",
        "cuantiles": settings.ml_quantiles,
        "acciones": settings.yf_acciones,
        "monedas": {t: settings.moneda_ticker(t) for t in settings.yf_acciones},
        "tipos": {t: settings.tipo_ticker(t) for t in settings.yf_acciones},
        "notas_moneda": {t: nota_moneda(t, settings) for t in settings.yf_acciones},
        "nota_sesgo": NOTA_SESGO_METADATA,
        "nota_sesgo_usuario": NOTA_SESGO_ACCION,
        "nota_adr008": NOTA_ADR008,
        "baseline": {
            "tipo": "cuantiles históricos "
            + ("expansivos" if settings.ml_baseline_window is None else "móviles")
            + " propios de cada acción",
            "ventana": settings.ml_baseline_window,
            "regla": "solo targets realizados: filas <= t-252 del calendario de la acción",
        },
    }


def ejecutar_acciones(
    df: pd.DataFrame,
    settings: Settings,
    n_trials: int | None = None,
    evaluar: bool = True,
) -> dict[str, Any]:
    """Validación de alternativas y, después, ÚNICA evaluación en test -> `acciones-v1`.

    Con `evaluar=False` solo valida (no toca el test ni guarda nada).
    """
    inicio = time.perf_counter()
    alphas = settings.ml_quantiles
    n_trials = n_trials or settings.ml_acciones_n_trials
    res = validar_alternativas(df, settings, n_trials)
    if not evaluar:
        return {"validacion": res, "test": None, "metadata": None, "version_dir": None}
    # Configuración congelada (alternativa, variables, hiperparámetros): test UNA vez.
    test = evaluar_test(res, settings)

    version = settings.model_version_acciones
    version_dir = directorio_version(settings, version)
    version_dir.mkdir(parents=True, exist_ok=True)
    objetos: dict[str, Any] = {"baseline": res["baseline"]}
    if test["modelos"]:
        objetos |= {f"p{round(a * 100)}": test["modelos"][a] for a in alphas}
    tabla_shap = _shap_csv(
        test["modelos"], res["train"][res["variables"]], version_dir / "shap_global.csv", settings
    )
    guardar_artefactos(version_dir, objetos)
    tr = res["train"]
    metadata = {
        "version": version,
        "tipo": "evaluado",
        **_base_metadata(settings),
        "alternativas_candidatas": {
            "baseline": "(a) cuantiles históricos expansivos propios de cada acción",
            "modelo": "(b) LightGBM cuantílico apilado de las 3 acciones con indicadores "
            f"one-hot, conjunto {settings.ml_acciones_conjunto_base} + técnicas",
            REFERENCIA: "(c) modelo de índices servido aplicado a las variables de la acción "
            "sin reentrenar (indice_ixic = 0); solo referencia, no elegible",
        },
        "criterio_eleccion": "por acción, menor pinball media (P10/P50/P90) en validación "
        "walk-forward entre (a) y (b), sobre las mismas filas",
        "alternativa_por_accion": res["eleccion"],
        "conjunto_base": settings.ml_acciones_conjunto_base,
        "variables": res["variables"],
        "variables_excluidas": settings.ml_excluded_features
        + settings.ml_featuresets[settings.ml_acciones_conjunto_base]
        + [COLUMNA_INDICADOR],
        "periodos": {
            "train": _rango(tr["fecha"]) | {"n_filas": int(len(tr))},
            "train_por_accion": _rangos_por_accion(tr),
            "purga_fechas": settings.ml_purge_days,
            "purga_exacta": "filas de train con fin_target (t+252 en el calendario de la "
            "acción) < inicio del test",
            "test": test["periodo_test"],
            "test_por_accion": test["test_por_accion"],
        },
        "validacion": {
            "esquema": "TimeSeriesSplit sobre fechas únicas (walk-forward expansivo) + purga "
            "exacta por fila (fin_target < inicio de la validación)",
            "n_splits": settings.ml_cv_splits,
            "gap": settings.ml_cv_gap,
            "test_size_fechas": settings.ml_cv_test_size,
            "n_trials_optuna": n_trials,
            "sampler": f"TPE(seed={settings.ml_seed})",
            "folds": res["folds_meta"],
            "referencia_indices": res["referencia"],
        },
        "mejores_hiperparametros": {nombre_cuantil(a): res["mejores"][a]["params"] for a in alphas},
        "pinball_cv_optuna": {nombre_cuantil(a): res["mejores"][a]["pinball_cv"] for a in alphas},
        "metricas_validacion": res["validacion"],
        "metricas_test": test["metricas_test"],
        "modelo_ajustado": bool(test["modelos"]),
        "shap_top": tabla_shap.head(15) if tabla_shap is not None else None,
        "tiempo_entrenamiento_s": time.perf_counter() - inicio,
    }
    guardar_metadata(version_dir, metadata)
    return {"validacion": res, "test": test, "metadata": metadata, "version_dir": version_dir}


def entrenar_kmeans_acciones(settings: Settings, obs: pd.DataFrame | None = None) -> dict[str, Any]:
    """K-Means con índices, ETFs, CETES y acciones (mismas variables y ventanas de 3 años).

    k fijado por `kmeans_k_acciones` (interpretabilidad, ADR-009); si es None, `kmeans_k`
    o la elección automática (Silueta + Davies-Bouldin, codo para desempatar). El óptimo
    por métricas siempre se calcula y se devuelve en `k_optimo` / `razon_optimo`.
    Agrega `comparacion_previa`: perfiles con el k de la versión servida, para documentar
    si cambian los perfiles de los instrumentos existentes.
    """
    if obs is None:
        tickers = [*settings.yf_tickers, *settings.yf_acciones]
        obs = clustering.cargar_observaciones(settings, tickers)
    X = clustering.StandardScaler().fit_transform(obs[clustering.VARIABLES])
    tabla = clustering.evaluar_k(X, settings.kmeans_k_range, settings.ml_seed)
    k_optimo, razon_optimo = clustering.elegir_k(tabla)
    if settings.kmeans_k_acciones is not None:
        k = settings.kmeans_k_acciones
        razon = (
            f"k={k} fijado por interpretabilidad (conservador, moderado y agresivo, igual que "
            f"el perfil de riesgo del usuario; ADR-009). El óptimo por métricas era k="
            f"{k_optimo}: {razon_optimo.split(': ', 1)[-1]}"
        )
    elif settings.kmeans_k is not None:
        k, razon = settings.kmeans_k, "k fijado en la configuración (kmeans_k)."
    else:
        k, razon = k_optimo, razon_optimo
    obs_ajuste = None
    if settings.kmeans_ajuste_sin_acciones:
        obs_ajuste = obs[~obs["instrumento"].isin(settings.yf_acciones)]
        razon += (
            " Centroides ajustados solo con índices, ETFs y CETES; las acciones se clasifican "
            "con ese modelo (con ellas en el ajuste, k = 3 junta a los índices con CETES)."
        )
    resultado = clustering.ajustar_perfiles(obs, k, settings.ml_seed, obs_ajuste)
    resultado.update(
        ajuste_sin_acciones=obs_ajuste is not None,
        tabla_k=tabla,
        k=k,
        razon=razon,
        k_optimo=k_optimo,
        razon_optimo=razon_optimo,
        n_observaciones=len(obs),
    )

    previo = directorio_version(settings, settings.model_version_produccion)
    k_previo = None
    if (previo / "metadata.json").exists():
        k_previo = (cargar_metadata(previo).get("kmeans") or {}).get("k_elegido")
    comparacion: dict[str, Any] = {"version_previa": previo.name, "k_previo": k_previo}
    if (previo / "perfiles_riesgo.csv").exists():
        antes = pd.read_csv(previo / "perfiles_riesgo.csv").set_index("instrumento")["perfil"]
        mismo_k = resultado
        if k_previo and int(k_previo) != k:
            mismo_k = clustering.ajustar_perfiles(obs, int(k_previo), settings.ml_seed, obs_ajuste)
        ahora = mismo_k["asignacion"].set_index("instrumento")["perfil"]
        comparacion["perfiles"] = [
            {
                "instrumento": str(i),
                "perfil_previo": str(antes[i]),
                "perfil_nuevo_mismo_k": str(ahora.get(i)),
                "cambia": bool(antes[i] != ahora.get(i)),
            }
            for i in antes.index
        ]
    resultado["comparacion_previa"] = comparacion
    return resultado


def ejecutar_produccion_acciones(
    df: pd.DataFrame, settings: Settings, obs_kmeans: pd.DataFrame | None = None
) -> dict[str, Any]:
    """Producción: misma elección, variables e hiperparámetros, con todas las filas con target.

    Guarda en `models/<model_version_acciones_produccion>/` el baseline, los modelos (si
    alguna acción usa el modelo), el K-Means con acciones y la metadata.
    """
    inicio = time.perf_counter()
    alphas = settings.ml_quantiles
    target = settings.ml_target
    base = settings.model_version_acciones
    version = settings.model_version_acciones_produccion
    if base == version:
        raise ValueError("La versión de producción debe ser distinta de la evaluada.")
    meta_base = cargar_metadata(directorio_version(settings, base))
    variables = list(meta_base["variables"])
    eleccion = dict(meta_base["alternativa_por_accion"])
    params = {a: dict(meta_base["mejores_hiperparametros"][nombre_cuantil(a)]) for a in alphas}

    datos = preparar_dataset_acciones(df, variables, settings)
    modelos = None
    if ALTERNATIVA_MODELO in eleccion.values():
        modelos = {
            a: crear_modelo(params[a], a, settings.ml_seed, settings.ml_n_jobs).fit(
                datos[variables], datos[target]
            )
            for a in alphas
        }
    baseline: BaselineHistorico = baseline_acciones(df, settings)

    version_dir = directorio_version(settings, version)
    version_dir.mkdir(parents=True, exist_ok=True)
    tabla_shap = _shap_csv(modelos, datos[variables], version_dir / "shap_global.csv", settings)

    km = entrenar_kmeans_acciones(settings, obs_kmeans)
    km["tabla_k"].to_csv(version_dir / "kmeans_metricas.csv", index=False)
    km["asignacion"].to_csv(version_dir / "perfiles_riesgo.csv", index=False)

    acciones_ctx = construir_contexto_acciones(
        modelos, baseline, variables, eleccion, df, settings, version
    )
    contexto = ContextoMC({}, {}, acciones=acciones_ctx, version=version)
    ejemplos = {}
    for t in acciones_ctx.cuantiles_anio1:
        r = simular(10_000, 3, t, settings=settings, contexto=contexto)
        ejemplos[t] = {k: v for k, v in r.items() if k != "trayectorias"}

    objetos: dict[str, Any] = {
        "baseline": baseline,
        "kmeans": {
            "kmeans": km["kmeans"],
            "scaler": km["scaler"],
            "etiquetas": km["etiquetas"],
            "variables": clustering.VARIABLES,
        },
    }
    if modelos:
        objetos |= {f"p{round(a * 100)}": modelos[a] for a in alphas}
    guardar_artefactos(version_dir, objetos)

    fechas = pd.DatetimeIndex(datos["fecha"])
    metadata = {
        "version": version,
        "tipo": "produccion",
        "basado_en": base,
        **_base_metadata(settings),
        "alternativa_por_accion": eleccion,
        "conjunto_base": meta_base.get("conjunto_base"),
        "variables": variables,
        "hiperparametros_origen": f"copiados de {base} (sin Optuna)",
        "mejores_hiperparametros": {nombre_cuantil(a): params[a] for a in alphas},
        "modelo_ajustado": bool(modelos),
        "periodo_entrenamiento": _rango(fechas)
        | {"n_filas": int(len(datos)), "por_accion": _rangos_por_accion(datos)},
        "esquema_entrenamiento": (
            "un solo ajuste con todas las filas con target no nulo (incluye test y purga de "
            f"{base}); sin Optuna, sin walk-forward, sin evaluación en test"
        ),
        "metricas_reportadas": {
            "fuente": base,
            "nota": f"{version} se entrenó con todos los datos, incluido el test de {base}; "
            f"no tiene métricas fuera de muestra propias. Las válidas son las de {base}.",
            "periodo_test": (meta_base.get("periodos") or {}).get("test"),
            "metricas_validacion": meta_base.get("metricas_validacion"),
            "metricas_test": meta_base.get("metricas_test"),
        },
        "shap_top": tabla_shap.head(15) if tabla_shap is not None else None,
        "kmeans": {
            "instrumentos": sorted(km["asignacion"]["instrumento"].unique()),
            "observacion": "instrumento x ventana móvil "
            f"{settings.kmeans_window_days} días (paso {settings.kmeans_step_days})",
            "desde": settings.kmeans_start_year,
            "n_observaciones": km["n_observaciones"],
            "variables": clustering.VARIABLES,
            "metricas_por_k": km["tabla_k"],
            "k_elegido": km["k"],
            "justificacion": km["razon"],
            "k_optimo_metricas": km["k_optimo"],
            "ajuste_sin_acciones": km["ajuste_sin_acciones"],
            "justificacion_optimo": km["razon_optimo"],
            "centroides": km["centroides"],
            "asignacion": km["asignacion"],
            "comparacion_version_previa": km["comparacion_previa"],
            "nota": "WALMEX.MX se mide en MXN y el Sharpe de todos usa CETES 28 como tasa "
            "libre de riesgo (en USD es una simplificación).",
        },
        "condiciones_actuales": {
            t: {
                "alternativa": acciones_ctx.alternativas[t],
                "fecha": acciones_ctx.fechas_condiciones.get(t),
                "cuantiles_anio1_simple": {
                    k: float(np.expm1(v)) for k, v in acciones_ctx.cuantiles_anio1[t].items()
                },
                "cuantiles_base_simple": {
                    k: float(np.expm1(v)) for k, v in acciones_ctx.cuantiles_base[t].items()
                },
            }
            for t in acciones_ctx.cuantiles_anio1
        },
        "montecarlo_ejemplo": {"monto": 10_000, "plazo_anios": 3, "resultados": ejemplos},
        "tiempo_entrenamiento_s": time.perf_counter() - inicio,
    }
    guardar_metadata(version_dir, metadata)
    return {
        "metadata": metadata,
        "kmeans": km,
        "ejemplos": ejemplos,
        "contexto": acciones_ctx,
        "version_dir": version_dir,
    }


def _imprimir_validacion(res: dict[str, Any]) -> None:
    """Tabla de pinball media de validación por acción y alternativa."""
    print("\n=== Validación walk-forward (pinball media, log) ===")
    for g, v in res["validacion"].items():
        ref = v.get(REFERENCIA)
        texto_ref = f" | ref. índices={ref['pinball_media']:.5f}" if ref else ""
        print(
            f"{g:10s} n={v['baseline']['n']:5d} baseline={v['baseline']['pinball_media']:.5f} "
            f"modelo={v['modelo']['pinball_media']:.5f}{texto_ref} "
            f"| cobertura b/m={v['baseline']['cobertura_p10_p90']:.3f}/"
            f"{v['modelo']['cobertura_p10_p90']:.3f}"
        )
    print("Elección por acción:", res["eleccion"])


def _imprimir_test(test: dict[str, Any]) -> None:
    """Tabla de la única evaluación en test."""
    print("\n=== Test (única evaluación, ADR-008) ===")
    cols = [
        "n",
        "rmse_log",
        "r2_log",
        "pinball_q10",
        "pinball_q50",
        "pinball_q90",
        "pinball_media",
        "cobertura_p10_p90",
    ]
    filas = []
    for t, e in test["metricas_test"].items():
        for quien in (ALTERNATIVA_BASELINE, ALTERNATIVA_MODELO):
            if quien in e:
                filas.append({"accion": t, "alternativa": quien, **{c: e[quien][c] for c in cols}})
    print(pd.DataFrame(filas).round(4).to_string(index=False))


def main(n_trials: int | None = None, evaluar: bool = True) -> None:
    """Valida las alternativas, evalúa el test una vez y guarda `acciones-v1`."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    inicio = time.perf_counter()
    settings = get_settings()
    salida = ejecutar_acciones(cargar_features(settings), settings, n_trials, evaluar)
    _imprimir_validacion(salida["validacion"])
    if not evaluar:
        print(f"Solo validación ({time.perf_counter() - inicio:.0f} s); no se guardó nada.")
        return
    _imprimir_test(salida["test"])
    print(f"\nHiperparámetros: {salida['metadata']['mejores_hiperparametros']}")
    print(f"Artefactos en {salida['version_dir'].resolve()}")
    print(f"Tiempo total: {time.perf_counter() - inicio:.0f} s")


def main_produccion() -> None:
    """Genera `acciones-v1-prod` a partir de `acciones-v1`."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    inicio = time.perf_counter()
    settings = get_settings()
    salida = ejecutar_produccion_acciones(cargar_features(settings), settings)
    km = salida["kmeans"]
    pd.set_option("display.width", 220)
    pd.set_option("display.max_columns", 30)
    print(f"\n=== K-Means con acciones: k={km['k']} ===")
    print(km["tabla_k"].round(4).to_string(index=False))
    print(km["razon"])
    print(km["asignacion"].round(3).to_string(index=False))
    print("Comparación con la versión previa:", km["comparacion_previa"])
    print("\n=== Monte Carlo 10 000, 3 años ===")
    for t, r in salida["ejemplos"].items():
        print(
            f"{t} ({r['moneda']}, {r['alternativa_anio1']}): P10={r['p10']:.0f} "
            f"P50={r['p50']:.0f} P90={r['p90']:.0f} prob_perdida={r['prob_perdida']:.3f}"
        )
    print(f"\nArtefactos en {salida['version_dir'].resolve()}")
    print(f"Tiempo total: {time.perf_counter() - inicio:.0f} s")


def _argumento_trials(argv: list[str]) -> int | None:
    """Valor de `--trials N` si viene en la línea de comandos."""
    if "--trials" in argv:
        return int(argv[argv.index("--trials") + 1])
    return None


if __name__ == "__main__":
    argumentos = sys.argv[1:]
    if "--produccion" in argumentos:
        main_produccion()
    else:
        main(_argumento_trials(argumentos), evaluar="--sin-test" not in argumentos)
