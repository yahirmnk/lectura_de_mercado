"""Modelos de corto plazo (1 y 3 meses): LightGBM cuantílico P10/P50/P90 por horizonte.

Uso: `uv run python -m ml.train_corto`               (experimento evaluado -> corto-v1)
     `uv run python -m ml.train_corto --produccion`  (todos los datos -> corto-v1-prod)
     `uv run python -m ml.train_corto --sin-test [--trials N]`  (solo validación, depurar)

Reglas (ADR-008, el test 2022-11-25 -> 2025-11-25 ya se usó con el modelo de 12 m):
1. Datos: ^GSPC e ^IXIC apilados (los ETFs usan su índice), target `target_ret_<h>`.
2. Partición: test FIJO = mismo periodo que v1 (`ml_corto_test_inicio/fin`); purga = h
   fechas entre el fin del train y el inicio del test.
3. Por horizonte, conjunto candidato y cuantil: Optuna (TPE) sobre walk-forward por fecha
   única con gap = h. Toda decisión (conjunto e hiperparámetros) se toma SOLO con la
   pinball media de validación.
4. El test se evalúa UNA vez, solo con el conjunto elegido y su configuración congelada,
   contra el baseline de cuantiles históricos expansivos del mismo horizonte.
5. Producción: mismas variables e hiperparámetros, reentrenado con todas las filas con
   target (sin Optuna ni evaluación); sus métricas válidas son las de la versión evaluada.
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
from ml.baseline import BaselineHistorico, nombre_cuantil
from ml.data import (
    cargar_features,
    columnas_corto,
    folds_por_fecha,
    preparar_dataset,
    separar_train_test_periodo,
)
from ml.metrics import metricas_cuantiles, ordenar_cuantiles
from ml.quantile import crear_modelo, optimizar_cuantil, predecir_ordenado, predicciones_cv
from ml.registry import (
    cargar_metadata,
    directorio_version,
    guardar_artefactos,
    guardar_metadata,
    subir_a_s3,
)

logger = logging.getLogger("ml.train_corto")

NOTA_ADR008 = (
    "ADR-008: el periodo de test 2022-11-25 -> 2025-11-25 ya se había usado con el modelo "
    "de 12 m. El conjunto de variables y los hiperparámetros se eligieron SOLO con "
    "walk-forward sobre el train (gap = horizonte); el test se evaluó una sola vez con la "
    "configuración congelada y solo para el conjunto elegido, y se reporta tal cual."
)
EJEMPLOS = ("SPY", "QQQ")


def target_horizonte(etiqueta: str) -> str:
    """Columna objetivo de un horizonte ('1m' -> 'target_ret_1m')."""
    return f"target_ret_{etiqueta}"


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
    """Métricas globales y por índice (ticker); `filas`, `y` y `preds` alineados por posición."""
    y_np = np.asarray(y, dtype=float)
    preds = preds.reset_index(drop=True)
    tickers = filas["ticker"].to_numpy()
    out = {"global": metricas_cuantiles(y_np, preds, alphas)}
    for ticker in sorted(set(tickers)):
        m = tickers == ticker
        out[str(ticker)] = metricas_cuantiles(y_np[m], preds.loc[m], alphas)
    return out


def diferencia_medianas(filas: pd.DataFrame, q50: np.ndarray) -> dict[str, float | int]:
    """Cuánto difieren las medianas de ^IXIC y ^GSPC en la misma fecha.

    Devuelve media de |P50_ixic - P50_gspc|, media de (ixic - gspc) y fracción de fechas
    con diferencia > 0.001 en log (0.1 %).
    """
    tabla = pd.DataFrame(
        {"fecha": filas["fecha"].to_numpy(), "ticker": filas["ticker"].to_numpy(), "q50": q50}
    ).pivot_table(index="fecha", columns="ticker", values="q50")
    if not {"^GSPC", "^IXIC"} <= set(tabla.columns):
        return {"n_fechas": 0}
    d = (tabla["^IXIC"] - tabla["^GSPC"]).dropna()
    return {
        "n_fechas": int(len(d)),
        "media_abs": float(d.abs().mean()),
        "media_ixic_menos_gspc": float(d.mean()),
        "fraccion_distintas": float((d.abs() > 1e-3).mean()),
    }


def particion_horizonte(
    df: pd.DataFrame, dias: int, target: str, settings: Settings
) -> tuple[pd.DatetimeIndex, pd.DatetimeIndex]:
    """Fechas de train y test del horizonte: test fijo, purga = `dias` fechas."""
    indices = df[df["ticker"].isin(settings.ml_train_tickers)]
    fechas_target = indices.index[indices[target].notna()]
    return separar_train_test_periodo(
        fechas_target, settings.ml_corto_test_inicio, settings.ml_corto_test_fin, dias
    )


def baseline_horizonte(
    df: pd.DataFrame, dias: int, target: str, settings: Settings
) -> BaselineHistorico:
    """Baseline de cuantiles históricos expansivos por índice para un horizonte."""
    indices = df[df["ticker"].isin(settings.ml_train_tickers)]
    return BaselineHistorico(
        settings.ml_quantiles, dias, settings.ml_baseline_window, settings.ml_baseline_min_obs
    ).fit(indices, target)


def validar_conjunto(
    conjunto: str,
    df: pd.DataFrame,
    etiqueta: str,
    dias: int,
    fechas_train: pd.DatetimeIndex,
    baseline: BaselineHistorico,
    settings: Settings,
    n_trials: int,
) -> dict[str, Any]:
    """Optuna + walk-forward (gap = horizonte) de un conjunto; SIN tocar el test."""
    alphas = settings.ml_quantiles
    target = target_horizonte(etiqueta)
    cols = columnas_corto(df, conjunto, settings)
    datos = preparar_dataset(df, cols, settings, target=target)
    tr = datos[datos["fecha"].isin(fechas_train)].reset_index(drop=True)
    folds = folds_por_fecha(tr["fecha"], settings.ml_cv_splits, dias, settings.ml_cv_test_size)
    X_tr, y_tr = tr[cols], tr[target]
    logger.info(
        "[%s] Conjunto %s: %d variables, train %d filas (%s a %s)",
        etiqueta,
        conjunto,
        len(cols),
        len(tr),
        tr["fecha"].min().date(),
        tr["fecha"].max().date(),
    )
    mejores: dict[float, dict] = {}
    oof = {}
    for a in alphas:
        t0 = time.perf_counter()
        params, valor = optimizar_cuantil(
            X_tr, y_tr, folds, a, n_trials, settings.ml_seed, settings.ml_n_jobs
        )
        oof[a], por_fold = predicciones_cv(
            params, X_tr, y_tr, folds, a, settings.ml_seed, settings.ml_n_jobs
        )
        mejores[a] = {"params": params, "pinball_cv": valor, "pinball_por_fold": por_fold}
        logger.info(
            "  [%s] %s alpha=%.1f pinball CV=%.5f (%.0f s)",
            etiqueta,
            conjunto,
            a,
            valor,
            time.perf_counter() - t0,
        )
    en_val = ~np.isnan(oof[alphas[0]])
    nombres = [nombre_cuantil(a) for a in alphas]
    pred_cv = pd.DataFrame(
        ordenar_cuantiles(np.column_stack([oof[a][en_val] for a in alphas])), columns=nombres
    )
    filas_val = tr.loc[en_val, ["fecha", "ticker"]].reset_index(drop=True)
    y_val = y_tr[en_val].reset_index(drop=True)
    base_val = baseline.predecir_filas(filas_val).reset_index(drop=True)
    return {
        "conjunto": conjunto,
        "variables": cols,
        "train": _rango(tr["fecha"]) | {"n_filas": len(tr)},
        "mejores": mejores,
        "validacion": {
            "modelo": metricas_por_indice(filas_val, y_val, pred_cv, alphas),
            "baseline": metricas_por_indice(filas_val, y_val, base_val, alphas),
            "diferencia_medianas": diferencia_medianas(filas_val, pred_cv["q50"].to_numpy()),
            "folds": [
                {
                    "train": _rango(tr["fecha"].iloc[i_tr]),
                    "validacion": _rango(tr["fecha"].iloc[i_va]),
                }
                for i_tr, i_va in folds
            ],
        },
        "datos_train": tr,
    }


def ajustar_y_evaluar_test(
    res: dict[str, Any],
    df: pd.DataFrame,
    etiqueta: str,
    fechas_test: pd.DatetimeIndex,
    baseline: BaselineHistorico,
    settings: Settings,
) -> dict[str, Any]:
    """Ajuste final con todo el train y ÚNICA evaluación en test del conjunto elegido."""
    alphas = settings.ml_quantiles
    target = target_horizonte(etiqueta)
    cols = res["variables"]
    tr = res["datos_train"]
    modelos = {
        a: crear_modelo(res["mejores"][a]["params"], a, settings.ml_seed, settings.ml_n_jobs).fit(
            tr[cols], tr[target]
        )
        for a in alphas
    }
    datos = preparar_dataset(df, cols, settings, target=target)
    te = datos[datos["fecha"].isin(fechas_test)].reset_index(drop=True)
    pred_te = predecir_ordenado(modelos, te[cols])
    base_te = baseline.predecir_filas(te[["fecha", "ticker"]]).reset_index(drop=True)
    return {
        "modelos": modelos,
        "test": _rango(te["fecha"]) | {"n_filas": len(te)},
        "test_metricas": {
            "modelo": metricas_por_indice(te, te[target], pred_te, alphas),
            "baseline": metricas_por_indice(te, te[target], base_te, alphas),
            "diferencia_medianas": diferencia_medianas(te, pred_te["q50"].to_numpy()),
        },
    }


def entrenar_horizonte(
    df: pd.DataFrame,
    etiqueta: str,
    dias: int,
    settings: Settings,
    n_trials: int,
    evaluar_test: bool = True,
) -> dict[str, Any]:
    """Valida todos los conjuntos, elige por validación y (opcional) evalúa el test una vez."""
    target = target_horizonte(etiqueta)
    fechas_train, fechas_test = particion_horizonte(df, dias, target, settings)
    logger.info(
        "[%s] Train hasta %s | purga %d fechas | test %s a %s",
        etiqueta,
        fechas_train.max().date(),
        dias,
        fechas_test.min().date(),
        fechas_test.max().date(),
    )
    baseline = baseline_horizonte(df, dias, target, settings)
    candidatos = {
        c: validar_conjunto(c, df, etiqueta, dias, fechas_train, baseline, settings, n_trials)
        for c in settings.ml_corto_conjuntos
    }
    ganador = min(
        candidatos,
        key=lambda c: candidatos[c]["validacion"]["modelo"]["global"]["pinball_media"],
    )
    logger.info("[%s] Conjunto elegido por pinball media de validación: %s", etiqueta, ganador)
    res = candidatos[ganador]
    salida = {
        "etiqueta": etiqueta,
        "dias": dias,
        "target": target,
        "ganador": ganador,
        "candidatos": candidatos,
        "baseline": baseline,
        "purga_fechas": dias,
        "fechas_test": fechas_test,
    }
    if evaluar_test:
        salida |= ajustar_y_evaluar_test(res, df, etiqueta, fechas_test, baseline, settings)
    return salida


def _resumen_candidato(r: dict[str, Any], alphas: list[float]) -> dict[str, Any]:
    """Resumen serializable de un conjunto candidato (solo validación)."""
    return {
        "n_variables": len(r["variables"]),
        "variables": r["variables"],
        "train": r["train"],
        "validacion_modelo": r["validacion"]["modelo"],
        "validacion_baseline": r["validacion"]["baseline"],
        "diferencia_medianas_validacion": r["validacion"]["diferencia_medianas"],
        "mejores_hiperparametros": {nombre_cuantil(a): r["mejores"][a]["params"] for a in alphas},
        "pinball_cv_optuna": {nombre_cuantil(a): r["mejores"][a]["pinball_cv"] for a in alphas},
        "pinball_por_fold": {
            nombre_cuantil(a): r["mejores"][a]["pinball_por_fold"] for a in alphas
        },
    }


def condiciones_actuales(
    modelos: dict[str, dict], baselines: dict, variables: dict[str, list[str]], df, settings
) -> dict[str, dict]:
    """Cuantiles (simple) del modelo y del baseline en la última fecha, por horizonte e índice."""
    from ml.montecarlo import construir_contextos_cortos

    dias = dict(settings.ml_corto_horizontes)
    ctx = construir_contextos_cortos(modelos, baselines, variables, dias, df, settings)
    out = {}
    for clave, c in ctx.items():
        out[clave] = {
            ind: {
                "fecha": c.fechas_condiciones[ind],
                "modelo_simple": {
                    k: float(np.expm1(v)) for k, v in c.cuantiles_modelo[ind].items()
                },
                "baseline_simple": {
                    k: float(np.expm1(v)) for k, v in c.cuantiles_base[ind].items()
                },
            }
            for ind in c.cuantiles_modelo
        }
        q = c.cuantiles_modelo
        out[clave]["p50_ixic_menos_gspc_log"] = float(q["^IXIC"]["q50"] - q["^GSPC"]["q50"])
    return out


def _shap(modelo, X: pd.DataFrame, settings: Settings) -> pd.DataFrame:
    """SHAP global del P50 en una muestra del entrenamiento."""
    from ml.quantile import shap_global

    muestra = X.sample(min(settings.ml_shap_sample, len(X)), random_state=settings.ml_seed)
    return shap_global(modelo, muestra)


def ejecutar_corto(
    df: pd.DataFrame,
    settings: Settings,
    n_trials: int | None = None,
    evaluar_test: bool = True,
) -> dict[str, Any]:
    """Validación de todos los horizontes y conjuntos y, después, ÚNICA evaluación en test.

    Con `evaluar_test=False` solo valida (no toca el test ni guarda nada). Con test,
    guarda artefactos y metadata en `models/<model_version_corto>/`. Devuelve
    {"resultados", "metadata", "actuales", "version_dir"}.
    """
    inicio = time.perf_counter()
    n_trials = n_trials or settings.ml_corto_n_trials
    alphas = settings.ml_quantiles
    version = settings.model_version_corto
    version_dir = directorio_version(settings, version)

    resultados, tiempos = {}, {}
    for etq, dias in settings.ml_corto_horizontes.items():
        t0 = time.perf_counter()
        # Primero SOLO validación en todos los horizontes (el test no se toca aquí).
        resultados[etq] = entrenar_horizonte(df, etq, dias, settings, n_trials, False)
        tiempos[etq] = time.perf_counter() - t0
    if not evaluar_test:
        return {"resultados": resultados, "metadata": None, "actuales": {}, "version_dir": None}
    # Configuración congelada: ÚNICA evaluación en test por horizonte (ADR-008).
    for etq, r in resultados.items():
        gan = r["candidatos"][r["ganador"]]
        r |= ajustar_y_evaluar_test(gan, df, etq, r["fechas_test"], r["baseline"], settings)
    version_dir.mkdir(parents=True, exist_ok=True)

    objetos: dict[str, Any] = {}
    horizontes_meta: dict[str, Any] = {}
    modelos_h, baselines_h, variables_h = {}, {}, {}
    for etq, r in resultados.items():
        gan = r["candidatos"][r["ganador"]]
        for a in alphas:
            objetos[f"h{etq}_p{round(a * 100)}"] = r["modelos"][a]
        objetos[f"baseline_h{etq}"] = r["baseline"]
        modelos_h[etq], baselines_h[etq], variables_h[etq] = (
            r["modelos"],
            r["baseline"],
            gan["variables"],
        )
        tabla_shap = _shap(r["modelos"][0.5], gan["datos_train"][gan["variables"]], settings)
        tabla_shap.to_csv(version_dir / f"shap_global_h{etq}.csv", index=False)
        horizontes_meta[etq] = {
            "dias": r["dias"],
            "target": r["target"],
            "conjunto_elegido": r["ganador"],
            "definicion_conjunto": settings.ml_corto_conjuntos[r["ganador"]],
            "variables": gan["variables"],
            "periodos": {
                "train": gan["train"],
                "purga_fechas": r["purga_fechas"],
                "test": r["test"],
            },
            "validacion": {
                "esquema": "TimeSeriesSplit sobre fechas únicas (walk-forward expansivo)",
                "n_splits": settings.ml_cv_splits,
                "gap": r["dias"],
                "test_size_fechas": settings.ml_cv_test_size,
                "n_trials_optuna": n_trials,
                "sampler": f"TPE(seed={settings.ml_seed})",
                "folds": gan["validacion"]["folds"],
            },
            "mejores_hiperparametros": {
                nombre_cuantil(a): gan["mejores"][a]["params"] for a in alphas
            },
            "metricas_validacion": {
                "modelo": gan["validacion"]["modelo"],
                "baseline": gan["validacion"]["baseline"],
                "diferencia_medianas": gan["validacion"]["diferencia_medianas"],
            },
            "metricas_test": r["test_metricas"],
            "comparacion_conjuntos": {
                c: _resumen_candidato(rc, alphas) for c, rc in r["candidatos"].items()
            },
            "shap_top": tabla_shap.head(15),
            "tiempo_s": tiempos[etq],
        }

    actuales = condiciones_actuales(modelos_h, baselines_h, variables_h, df, settings)
    guardar_artefactos(version_dir, objetos)
    duracion = time.perf_counter() - inicio
    metadata = {
        "version": version,
        "tipo": "evaluado",
        "fecha_entrenamiento": datetime.now().isoformat(timespec="seconds"),
        "python": platform.python_version(),
        "escala_target": "log-rendimiento; simple = exp(x) - 1",
        "cuantiles": alphas,
        "tickers_entrenamiento": settings.ml_train_tickers,
        "mapeo_etf_indice": settings.ml_etf_index_map,
        "criterio_eleccion": "menor pinball media (P10/P50/P90) en validación walk-forward",
        "conjuntos_candidatos": settings.ml_corto_conjuntos,
        "variables_tecnicas": settings.ml_technical_features,
        "interacciones": settings.ml_corto_interacciones,
        "baseline": {
            "tipo": "cuantiles históricos "
            + ("expansivos" if settings.ml_baseline_window is None else "móviles"),
            "ventana": settings.ml_baseline_window,
            "regla": "solo targets realizados: filas <= t-h del mismo índice",
        },
        "nota_adr008": NOTA_ADR008,
        "horizontes": horizontes_meta,
        "condiciones_actuales": actuales,
        "tiempo_entrenamiento_s": duracion,
    }
    guardar_metadata(version_dir, metadata)
    return {
        "resultados": resultados,
        "metadata": metadata,
        "actuales": actuales,
        "version_dir": version_dir,
    }


def main(n_trials: int | None = None, evaluar_test: bool = True) -> None:
    """Entrena y evalúa (una vez) los modelos cortos y los guarda en `model_version_corto`.

    Con `evaluar_test=False` solo corre la validación walk-forward, imprime la comparación
    de conjuntos y NO toca el test ni guarda artefactos (para depurar sin ver el test).
    """
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    inicio = time.perf_counter()
    settings = get_settings()
    salida = ejecutar_corto(cargar_features(settings), settings, n_trials, evaluar_test)
    _imprimir(salida["resultados"], salida["actuales"], settings.ml_quantiles)
    if not evaluar_test:
        print(f"Solo validación ({time.perf_counter() - inicio:.0f} s); no se guardó nada.")
        return
    claves = subir_a_s3(salida["version_dir"], settings)
    print(f"\nArtefactos en {salida['version_dir'].resolve()} | S3: {len(claves)} archivos")
    print(f"Tiempo total: {time.perf_counter() - inicio:.0f} s")


def _imprimir(resultados: dict, actuales: dict, alphas: list[float]) -> None:
    """Resumen en consola: validación por conjunto y test del elegido."""
    cols = [
        "n",
        "rmse_log",
        "r2_log",
        "pinball_q10",
        "pinball_q50",
        "pinball_q90",
        "pinball_media",
        "cobertura_p10_p90",
        "ancho_medio_simple",
    ]
    for etq, r in resultados.items():
        print(f"\n=== Horizonte {etq}: validación walk-forward (pinball media global) ===")
        for c, rc in r["candidatos"].items():
            v = rc["validacion"]
            dif = v["diferencia_medianas"].get("media_abs", float("nan"))
            print(
                f"{c:>3}: modelo={v['modelo']['global']['pinball_media']:.5f} "
                f"baseline={v['baseline']['global']['pinball_media']:.5f} | "
                f"|P50 ixic-gspc| medio={dif:.4f}"
            )
        print(f"Elegido: {r['ganador']}")
        if "test_metricas" in r:
            filas = []
            for quien in ("modelo", "baseline"):
                for grupo, m in r["test_metricas"][quien].items():
                    filas.append({"quien": quien, "grupo": grupo, **{k: m[k] for k in cols}})
            print(f"--- Test (única evaluación) {etq} ---")
            print(pd.DataFrame(filas).round(4).to_string(index=False))
    print("\n=== Condiciones actuales (simple) ===")
    for clave, d in actuales.items():
        for ind in ("^GSPC", "^IXIC"):
            m = d[ind]["modelo_simple"]
            print(f"{clave} {ind}: " + " ".join(f"{k}={v:+.4f}" for k, v in m.items()))


# ------------------------------------------------------------ producción
def entrenar_produccion_corto(
    df: pd.DataFrame, metadata_base: dict[str, Any], settings: Settings
) -> dict[str, Any]:
    """Reentrena cada horizonte con TODAS las filas con target, con las variables e
    hiperparámetros de la versión evaluada (sin Optuna ni evaluación)."""
    alphas = settings.ml_quantiles
    salida = {}
    for etq, info in metadata_base["horizontes"].items():
        target = info["target"]
        variables = list(info["variables"])
        mejores = info["mejores_hiperparametros"]
        params = {a: dict(mejores[nombre_cuantil(a)]) for a in alphas}
        datos = preparar_dataset(df, variables, settings, target=target)
        X, y = datos[variables], datos[target]
        modelos = {
            a: crear_modelo(params[a], a, settings.ml_seed, settings.ml_n_jobs).fit(X, y)
            for a in alphas
        }
        baseline = baseline_horizonte(df, int(info["dias"]), target, settings)
        fechas = pd.DatetimeIndex(datos["fecha"])
        salida[etq] = {
            "dias": int(info["dias"]),
            "target": target,
            "conjunto": info.get("conjunto_elegido"),
            "variables": variables,
            "hiperparametros": params,
            "modelos": modelos,
            "baseline": baseline,
            "periodo": {
                "inicio": fechas.min().date().isoformat(),
                "fin": fechas.max().date().isoformat(),
                "n_fechas": int(fechas.nunique()),
                "n_filas": int(len(datos)),
            },
        }
    return salida


def metadata_produccion_corto(
    res: dict[str, Any], metadata_base: dict[str, Any], settings: Settings
) -> dict[str, Any]:
    """Metadata de producción; las métricas son copia de la versión evaluada."""
    alphas = settings.ml_quantiles
    base = str(metadata_base.get("version", settings.model_version_corto))
    version = settings.model_version_corto_produccion
    return {
        "version": version,
        "tipo": "produccion",
        "basado_en": base,
        "fecha_entrenamiento": datetime.now().isoformat(timespec="seconds"),
        "python": platform.python_version(),
        "escala_target": "log-rendimiento; simple = exp(x) - 1",
        "cuantiles": alphas,
        "tickers_entrenamiento": settings.ml_train_tickers,
        "mapeo_etf_indice": settings.ml_etf_index_map,
        "hiperparametros_origen": f"copiados de {base} (sin Optuna)",
        "esquema_entrenamiento": (
            "un solo ajuste por horizonte y cuantil con todas las filas con target no nulo "
            f"(incluye test y purga de {base}); sin Optuna, sin walk-forward, sin test"
        ),
        "horizontes": {
            etq: {
                "dias": r["dias"],
                "target": r["target"],
                "conjunto": r["conjunto"],
                "variables": r["variables"],
                "mejores_hiperparametros": {
                    nombre_cuantil(a): r["hiperparametros"][a] for a in alphas
                },
                "periodo_entrenamiento": r["periodo"],
            }
            for etq, r in res.items()
        },
        "metricas_reportadas": {
            "fuente": base,
            "nota": (
                f"{version} se entrenó con todos los datos, incluido el test de {base}; no "
                f"tiene métricas fuera de muestra propias. Las métricas válidas son las de {base}."
            ),
            "metricas_test": {
                etq: {
                    "periodo_test": (info.get("periodos") or {}).get("test"),
                    "metricas": info.get("metricas_test"),
                }
                for etq, info in metadata_base["horizontes"].items()
            },
        },
        "nota_adr008": metadata_base.get("nota_adr008"),
    }


def ejecutar_produccion_corto(df: pd.DataFrame, settings: Settings) -> dict[str, Any]:
    """Reentrena con todos los datos y guarda `models/<model_version_corto_produccion>/`.

    Lee variables e hiperparámetros de `models/<model_version_corto>/metadata.json`.
    Devuelve {"res", "ejemplos", "metadata", "version_dir"}.
    """
    from ml.montecarlo import ContextoMC, construir_contextos_cortos, simular

    inicio = time.perf_counter()
    base, version = settings.model_version_corto, settings.model_version_corto_produccion
    if base == version:
        raise ValueError("La versión de producción debe ser distinta de la versión evaluada.")
    metadata_base = cargar_metadata(directorio_version(settings, base))
    res = entrenar_produccion_corto(df, metadata_base, settings)

    version_dir = directorio_version(settings, version)
    objetos: dict[str, Any] = {}
    for etq, r in res.items():
        for a in settings.ml_quantiles:
            objetos[f"h{etq}_p{round(a * 100)}"] = r["modelos"][a]
        objetos[f"baseline_h{etq}"] = r["baseline"]
    guardar_artefactos(version_dir, objetos)

    cortos = construir_contextos_cortos(
        {e: r["modelos"] for e, r in res.items()},
        {e: r["baseline"] for e, r in res.items()},
        {e: r["variables"] for e, r in res.items()},
        {e: r["dias"] for e, r in res.items()},
        df,
        settings,
        version,
    )
    ruta_macro = Path(settings.data_dir) / "processed" / "macro_disponible.parquet"
    macro = pd.read_parquet(ruta_macro) if ruta_macro.exists() else None
    tasa = float(macro["cetes28"].dropna().iloc[-1]) if macro is not None else None
    ctx = ContextoMC({}, {}, tasa, None, cortos=cortos)
    ejemplos = {}
    for clave in cortos:
        for inst in (*EJEMPLOS, *([settings.cetes_instrument] if tasa is not None else [])):
            r = simular(10_000, 1, inst, horizonte=clave, settings=settings, contexto=ctx)
            ejemplos.setdefault(clave, {})[inst] = {
                k: v for k, v in r.items() if k not in ("trayectorias", "supuestos")
            }
    metadata = metadata_produccion_corto(res, metadata_base, settings)
    metadata["montecarlo_ejemplo"] = {"monto": 10_000, "resultados": ejemplos}
    metadata["condiciones_actuales"] = {
        clave: {
            ind: {
                "fecha": c.fechas_condiciones[ind],
                "modelo_simple": {
                    k: float(np.expm1(v)) for k, v in c.cuantiles_modelo[ind].items()
                },
            }
            for ind in c.cuantiles_modelo
        }
        for clave, c in cortos.items()
    }
    metadata["tiempo_entrenamiento_s"] = time.perf_counter() - inicio
    guardar_metadata(version_dir, metadata)
    return {"res": res, "ejemplos": ejemplos, "metadata": metadata, "version_dir": version_dir}


def main_produccion() -> None:
    """Genera `model_version_corto_produccion` a partir de `model_version_corto`."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    settings = get_settings()
    salida = ejecutar_produccion_corto(cargar_features(settings), settings)
    res, ejemplos, version_dir = salida["res"], salida["ejemplos"], salida["version_dir"]
    claves = subir_a_s3(version_dir, settings)
    version, base = settings.model_version_corto_produccion, settings.model_version_corto
    print(f"\n=== Producción {version} (basada en {base}) ===")
    for etq, r in res.items():
        p = r["periodo"]
        print(
            f"{etq}: conjunto {r['conjunto']} | {p['inicio']} a {p['fin']} | {p['n_filas']} filas"
        )
    for clave, d in ejemplos.items():
        for inst, r in d.items():
            print(
                f"{clave} {inst}: P10={r['p10']:.0f} P50={r['p50']:.0f} P90={r['p90']:.0f} "
                f"prob_perdida={r['prob_perdida']:.3f}"
            )
    print(f"\nArtefactos en {version_dir.resolve()} | S3: {len(claves)} archivos")


if __name__ == "__main__":
    argumentos = sys.argv[1:]
    if "--produccion" in argumentos:
        main_produccion()
    else:
        trials = None
        if "--trials" in argumentos:
            trials = int(argumentos[argumentos.index("--trials") + 1])
        main(trials, evaluar_test="--sin-test" not in argumentos)
