"""Entrenamiento de ProyectaIA.

Uso: `uv run python -m ml.train` (experimento evaluado)
     `uv run python -m ml.train --produccion` (equivale a `python -m ml.train_produccion`:
     reentrena con todos los datos usando variables e hiperparámetros de la versión base)

1. Datos: ^GSPC e ^IXIC apilados; conjuntos de variables A (con tasa objetivo, 2008+),
   B (sin tasa objetivo ni spread CETES-objetivo, ~1992+) y C (B sin niveles de tasas).
2. Partición: test = últimos `ml_test_years` años con target; purga de 252 fechas.
3. Por conjunto y cuantil: Optuna (TPE) sobre walk-forward por fecha con gap=252,
   reentrenamiento final con todo el train y evaluación en test contra el baseline.
4. Se elige el conjunto con menor pinball media de VALIDACIÓN (no de test).
5. SHAP global del P50, K-Means de perfiles de riesgo, ejemplo de Monte Carlo.
6. Artefactos y metadata en `models/<version>/` (S3 opcional).
"""

import logging
import platform
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from core.config import Settings, get_settings
from ml import clustering
from ml.baseline import BaselineHistorico, nombre_cuantil
from ml.data import (
    cargar_features,
    columnas_conjunto,
    folds_por_fecha,
    preparar_dataset,
    separar_train_test,
)
from ml.metrics import metricas_cuantiles, ordenar_cuantiles
from ml.montecarlo import construir_contexto, simular
from ml.quantile import (
    crear_modelo,
    optimizar_cuantil,
    predecir_ordenado,
    predicciones_cv,
    shap_global,
)
from ml.registry import directorio_version, guardar_artefactos, guardar_metadata, subir_a_s3

logger = logging.getLogger("ml.train")


def _rango(fechas: pd.Series | pd.DatetimeIndex) -> dict[str, str | int]:
    """Inicio, fin y número de fechas únicas."""
    f = pd.DatetimeIndex(fechas)
    return {
        "inicio": f.min().date().isoformat(),
        "fin": f.max().date().isoformat(),
        "n_fechas": int(f.nunique()),
    }


def metricas_por_indice(
    filas: pd.DataFrame, y: pd.Series, preds: pd.DataFrame, alphas: list[float]
) -> dict[str, dict]:
    """Métricas globales y por índice (ticker)."""
    out = {"global": metricas_cuantiles(y.to_numpy(), preds, alphas)}
    for ticker in sorted(filas["ticker"].unique()):
        m = (filas["ticker"] == ticker).to_numpy()
        out[ticker] = metricas_cuantiles(y.to_numpy()[m], preds.loc[m], alphas)
    return out


def entrenar_conjunto(
    conjunto: str,
    df: pd.DataFrame,
    fechas_train: pd.DatetimeIndex,
    fechas_test: pd.DatetimeIndex,
    baseline: BaselineHistorico,
    settings: Settings,
) -> dict:
    """Optuna + walk-forward + ajuste final + test de un conjunto de variables."""
    alphas = settings.ml_quantiles
    target = settings.ml_target
    cols = columnas_conjunto(df, conjunto, settings)
    datos = preparar_dataset(df, cols, settings)
    tr = datos[datos["fecha"].isin(fechas_train)].reset_index(drop=True)
    te = datos[datos["fecha"].isin(fechas_test)].reset_index(drop=True)
    folds = folds_por_fecha(
        tr["fecha"], settings.ml_cv_splits, settings.ml_cv_gap, settings.ml_cv_test_size
    )
    X_tr, y_tr = tr[cols], tr[target]
    logger.info(
        "Conjunto %s: %d variables, train %d filas (%s a %s), test %d filas",
        conjunto,
        len(cols),
        len(tr),
        tr["fecha"].min().date(),
        tr["fecha"].max().date(),
        len(te),
    )

    mejores: dict[float, dict] = {}
    oof = {}
    for a in alphas:
        t0 = time.perf_counter()
        params, valor = optimizar_cuantil(
            X_tr, y_tr, folds, a, settings.ml_n_trials, settings.ml_seed, settings.ml_n_jobs
        )
        oof[a], por_fold = predicciones_cv(
            params, X_tr, y_tr, folds, a, settings.ml_seed, settings.ml_n_jobs
        )
        mejores[a] = {"params": params, "pinball_cv": valor, "pinball_por_fold": por_fold}
        logger.info(
            "  %s alpha=%.1f pinball CV=%.5f (%.0f s)", conjunto, a, valor, time.perf_counter() - t0
        )

    # Validación: predicciones fuera de muestra ordenadas por fila vs baseline en las mismas filas.
    en_val = ~np.isnan(oof[alphas[0]])
    nombres = [nombre_cuantil(a) for a in alphas]
    pred_cv = pd.DataFrame(
        ordenar_cuantiles(np.column_stack([oof[a][en_val] for a in alphas])), columns=nombres
    )
    filas_val = tr.loc[en_val, ["fecha", "ticker"]].reset_index(drop=True)
    y_val = y_tr[en_val].reset_index(drop=True)
    base_val = baseline.predecir_filas(filas_val).reset_index(drop=True)
    validacion = {
        "modelo": metricas_cuantiles(y_val.to_numpy(), pred_cv, alphas),
        "baseline": metricas_cuantiles(y_val.to_numpy(), base_val, alphas),
        "folds": [
            {
                "train": _rango(tr["fecha"].iloc[i_tr]),
                "validacion": _rango(tr["fecha"].iloc[i_va]),
            }
            for i_tr, i_va in folds
        ],
    }

    modelos = {}
    for a in alphas:
        modelo = crear_modelo(mejores[a]["params"], a, settings.ml_seed, settings.ml_n_jobs)
        modelos[a] = modelo.fit(X_tr, y_tr)
    pred_te = predecir_ordenado(modelos, te[cols])
    base_te = baseline.predecir_filas(te[["fecha", "ticker"]])
    test = {
        "modelo": metricas_por_indice(te, te[target], pred_te, alphas),
        "baseline": metricas_por_indice(te, te[target], base_te, alphas),
    }
    return {
        "conjunto": conjunto,
        "variables": cols,
        "train": _rango(tr["fecha"]) | {"n_filas": len(tr)},
        "test": _rango(te["fecha"]) | {"n_filas": len(te)},
        "mejores": mejores,
        "validacion": validacion,
        "test_metricas": test,
        "modelos": modelos,
        "X_train": X_tr,
    }


def entrenar_kmeans(settings: Settings) -> dict:
    """K-Means de perfiles de riesgo con selección de k documentada."""
    obs = clustering.cargar_observaciones(settings)
    X = clustering.StandardScaler().fit_transform(obs[clustering.VARIABLES])
    tabla = clustering.evaluar_k(X, settings.kmeans_k_range, settings.ml_seed)
    if settings.kmeans_k is not None:
        k, razon = settings.kmeans_k, "k fijado en la configuración (kmeans_k)."
    else:
        k, razon = clustering.elegir_k(tabla)
    resultado = clustering.ajustar_perfiles(obs, k, settings.ml_seed)
    resultado.update(tabla_k=tabla, k=k, razon=razon, n_observaciones=len(obs))
    return resultado


def _figura_shap(tabla: pd.DataFrame, ruta: Path) -> None:
    """Gráfica de barras (HTML de plotly) con la importancia SHAP global."""
    import plotly.graph_objects as go

    top = tabla.head(20).iloc[::-1]
    fig = go.Figure(go.Bar(x=top["mean_abs_shap"], y=top["variable"], orientation="h"))
    fig.update_layout(
        title="Importancia global SHAP (P50, media |SHAP|)",
        template="plotly_dark",
        xaxis_title="media |SHAP| (log-rendimiento 12 m)",
        height=600,
    )
    fig.write_html(ruta, include_plotlyjs="cdn")


def _tabla_resumen(res: dict) -> pd.DataFrame:
    """Tabla compacta modelo vs baseline en test (global y por índice)."""
    filas = []
    for quien in ("modelo", "baseline"):
        for grupo, m in res["test_metricas"][quien].items():
            filas.append({"modelo": quien, "grupo": grupo, **m})
    cols = [
        "modelo",
        "grupo",
        "n",
        "rmse_log",
        "r2_log",
        "rmse_simple",
        "r2_simple",
        "pinball_q10",
        "pinball_q50",
        "pinball_q90",
        "pinball_media",
        "cobertura_p10_p90",
        "ancho_medio_simple",
    ]
    return pd.DataFrame(filas)[cols]


def main() -> None:
    """Entrena, evalúa y registra la versión configurada del modelo."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    inicio = time.perf_counter()
    settings = get_settings()
    alphas = settings.ml_quantiles
    df = cargar_features(settings)
    indices = df[df["ticker"].isin(settings.ml_train_tickers)]
    fechas_target = indices.index[indices[settings.ml_target].notna()]
    fechas_train, fechas_test = separar_train_test(
        fechas_target, settings.ml_test_years, settings.ml_purge_days
    )
    logger.info(
        "Train hasta %s | purga %d fechas | test %s a %s",
        fechas_train.max().date(),
        settings.ml_purge_days,
        fechas_test.min().date(),
        fechas_test.max().date(),
    )
    baseline = BaselineHistorico(
        alphas,
        settings.ml_horizon_days,
        settings.ml_baseline_window,
        settings.ml_baseline_min_obs,
    ).fit(indices, settings.ml_target)

    resultados = {
        c: entrenar_conjunto(c, df, fechas_train, fechas_test, baseline, settings)
        for c in settings.ml_featuresets
    }
    ganador = min(resultados, key=lambda c: resultados[c]["validacion"]["modelo"]["pinball_media"])
    res = resultados[ganador]
    logger.info("Conjunto ganador por pinball media de validación: %s", ganador)
    t_supervisado = time.perf_counter() - inicio

    version_dir = directorio_version(settings)
    version_dir.mkdir(parents=True, exist_ok=True)

    # SHAP global del P50 (muestra del train).
    X_tr = res["X_train"]
    muestra = X_tr.sample(min(settings.ml_shap_sample, len(X_tr)), random_state=settings.ml_seed)
    tabla_shap = shap_global(res["modelos"][0.5], muestra)
    tabla_shap.to_csv(version_dir / "shap_global.csv", index=False)
    (version_dir / "shap_global.json").write_text(
        tabla_shap.to_json(orient="records", force_ascii=False, indent=2), encoding="utf-8"
    )
    _figura_shap(tabla_shap, version_dir / "shap_global.html")

    # K-Means.
    km = entrenar_kmeans(settings)
    km["tabla_k"].to_csv(version_dir / "kmeans_metricas.csv", index=False)
    km["asignacion"].to_csv(version_dir / "perfiles_riesgo.csv", index=False)

    # Monte Carlo de ejemplo con los modelos ya entrenados.
    ruta_macro = Path(settings.data_dir) / "processed" / "macro_disponible.parquet"
    macro = pd.read_parquet(ruta_macro) if ruta_macro.exists() else None
    contexto = construir_contexto(res["modelos"], baseline, res["variables"], df, macro, settings)
    ejemplos = {}
    for inst in ("SPY", "QQQ", settings.cetes_instrument):
        r = simular(10_000, 3, inst, settings=settings, contexto=contexto)
        ejemplos[inst] = {k: v for k, v in r.items() if k != "trayectorias"}

    guardar_artefactos(
        version_dir,
        {
            **{f"p{round(a * 100)}": res["modelos"][a] for a in alphas},
            "kmeans": {
                "kmeans": km["kmeans"],
                "scaler": km["scaler"],
                "etiquetas": km["etiquetas"],
                "variables": clustering.VARIABLES,
            },
            "baseline": baseline,
        },
    )
    duracion = time.perf_counter() - inicio
    comparacion = {
        c: {
            "n_variables": len(r["variables"]),
            "variables": r["variables"],
            "train": r["train"],
            "validacion_modelo": r["validacion"]["modelo"],
            "validacion_baseline": r["validacion"]["baseline"],
            "folds": r["validacion"]["folds"],
            "test_modelo": r["test_metricas"]["modelo"],
            "test_baseline": r["test_metricas"]["baseline"],
            "mejores_hiperparametros": {
                nombre_cuantil(a): r["mejores"][a]["params"] for a in alphas
            },
            "pinball_cv_optuna": {nombre_cuantil(a): r["mejores"][a]["pinball_cv"] for a in alphas},
        }
        for c, r in resultados.items()
    }
    metadata = {
        "version": settings.model_version,
        "fecha_entrenamiento": datetime.now().isoformat(timespec="seconds"),
        "python": platform.python_version(),
        "target": settings.ml_target,
        "escala_target": "log-rendimiento; simple = exp(x) - 1",
        "cuantiles": alphas,
        "tickers_entrenamiento": settings.ml_train_tickers,
        "mapeo_etf_indice": settings.ml_etf_index_map,
        "conjunto_elegido": ganador,
        "criterio_eleccion": "menor pinball media (P10/P50/P90) en validación walk-forward",
        "variables": res["variables"],
        "variables_excluidas": settings.ml_excluded_features + settings.ml_featuresets[ganador],
        "conjuntos_candidatos": settings.ml_featuresets,
        "periodos": {
            "train": res["train"],
            "purga_fechas": settings.ml_purge_days,
            "test": res["test"],
        },
        "validacion": {
            "esquema": "TimeSeriesSplit sobre fechas únicas (walk-forward expansivo)",
            "n_splits": settings.ml_cv_splits,
            "gap": settings.ml_cv_gap,
            "test_size_fechas": settings.ml_cv_test_size,
            "n_trials_optuna": settings.ml_n_trials,
            "sampler": f"TPE(seed={settings.ml_seed})",
        },
        "baseline": {
            "tipo": "cuantiles históricos "
            + ("expansivos" if settings.ml_baseline_window is None else "móviles"),
            "ventana": settings.ml_baseline_window,
            "regla": "solo targets realizados: filas <= t-252 del mismo índice",
        },
        "mejores_hiperparametros": comparacion[ganador]["mejores_hiperparametros"],
        "metricas_validacion": {
            "modelo": res["validacion"]["modelo"],
            "baseline": res["validacion"]["baseline"],
        },
        "metricas_test": res["test_metricas"],
        "comparacion_conjuntos": comparacion,
        "shap_top": tabla_shap.head(15),
        "kmeans": {
            "observacion": "instrumento x ventana móvil "
            f"{settings.kmeans_window_days} días (paso {settings.kmeans_step_days})",
            "desde": settings.kmeans_start_year,
            "n_observaciones": km["n_observaciones"],
            "variables": clustering.VARIABLES,
            "metricas_por_k": km["tabla_k"],
            "k_elegido": km["k"],
            "justificacion": km["razon"],
            "centroides": km["centroides"],
            "asignacion": km["asignacion"],
        },
        "montecarlo_ejemplo": {"monto": 10_000, "plazo_anios": 3, "resultados": ejemplos},
        "tiempo_entrenamiento_s": {"supervisado": t_supervisado, "total": duracion},
    }
    guardar_metadata(version_dir, metadata)
    claves = subir_a_s3(version_dir, settings)

    pd.set_option("display.width", 200)
    pd.set_option("display.max_columns", 30)
    print("\n=== Comparación de conjuntos (pinball media) ===")
    for c, r in comparacion.items():
        print(
            f"{c}: validación modelo={r['validacion_modelo']['pinball_media']:.5f} "
            f"baseline={r['validacion_baseline']['pinball_media']:.5f} | test modelo="
            f"{r['test_modelo']['global']['pinball_media']:.5f} "
            f"baseline={r['test_baseline']['global']['pinball_media']:.5f}"
        )
    print(f"\n=== Test, conjunto {ganador} ===")
    print(_tabla_resumen(res).round(4).to_string(index=False))
    print("\n=== K-Means ===")
    print(km["tabla_k"].round(4).to_string(index=False))
    print(km["razon"])
    print(km["asignacion"].round(3).to_string(index=False))
    print("\n=== SHAP top 10 ===")
    print(tabla_shap.head(10).round(5).to_string(index=False))
    print("\n=== Monte Carlo 10 000, 3 años ===")
    for inst, r in ejemplos.items():
        print(
            f"{inst}: P10={r['p10']:.0f} P50={r['p50']:.0f} P90={r['p90']:.0f} "
            f"prob_perdida={r['prob_perdida']:.3f}"
        )
    print(f"\nArtefactos en {version_dir.resolve()} | S3: {len(claves)} archivos")
    print(f"Tiempo total: {duracion:.0f} s")


if __name__ == "__main__":
    import sys

    if "--produccion" in sys.argv[1:]:
        from ml.train_produccion import main as main_produccion

        main_produccion()
    else:
        main()
