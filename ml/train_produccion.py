"""Modelo de producción: reentrena con TODOS los datos y la configuración de una versión base.

Uso: `uv run python -m ml.train_produccion`

- Lee `models/<model_version_base_produccion>/metadata.json` (v1) y reutiliza EXACTAMENTE su
  lista de variables (conjunto elegido) y sus mejores hiperparámetros por cuantil.
- No corre Optuna, ni walk-forward, ni evaluación en test: entrena P10/P50/P90 con todas las
  filas de ^GSPC e ^IXIC con target a 12 meses no nulo (incluidos el test y la purga de v1).
- Reentrena el baseline (cuantiles históricos con todos los targets realizados) y el K-Means
  (misma configuración, k fijo = k elegido en la versión base) para que la versión sea
  autocontenida.
- La metadata NO trae métricas propias: copia las de test de la versión base y lo indica en
  `metricas_reportadas` (las únicas métricas fuera de muestra válidas son las de v1).
- Escribe en `models/<model_version_produccion>/` (v2) y sube a S3 si está habilitado.
"""

import logging
import platform
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from core.config import Settings, get_settings
from ml import clustering
from ml.baseline import BaselineHistorico, nombre_cuantil
from ml.data import cargar_features, columnas_conjunto, preparar_dataset
from ml.quantile import crear_modelo, shap_global
from ml.registry import (
    cargar_metadata,
    directorio_version,
    guardar_artefactos,
    guardar_metadata,
    subir_a_s3,
)

logger = logging.getLogger("ml.train_produccion")


def nota_metricas(version: str, base: str) -> str:
    """Aviso de que la versión de producción no tiene métricas fuera de muestra propias."""
    return (
        f"{version} se entrenó con todos los datos, incluido el test de {base}; no tiene "
        f"métricas fuera de muestra propias. Las métricas válidas son las de {base}."
    )


def hiperparametros_base(metadata_base: dict[str, Any], alphas: list[float]) -> dict[float, dict]:
    """Hiperparámetros por cuantil copiados de la metadata de la versión base."""
    mejores = metadata_base["mejores_hiperparametros"]
    faltan = [nombre_cuantil(a) for a in alphas if nombre_cuantil(a) not in mejores]
    if faltan:
        raise ValueError(f"La versión base no tiene hiperparámetros para: {faltan}")
    return {a: dict(mejores[nombre_cuantil(a)]) for a in alphas}


def entrenar_produccion(
    df: pd.DataFrame, metadata_base: dict[str, Any], settings: Settings
) -> dict[str, Any]:
    """Entrena P10/P50/P90 y el baseline con todas las filas con target (sin evaluación).

    `df` es el formato largo de `features_all.parquet`. Las variables son exactamente las
    de `metadata_base["variables"]` (incluye `indice_ixic` si la base lo usó).
    """
    alphas = settings.ml_quantiles
    target = settings.ml_target
    variables = list(metadata_base["variables"])
    disponibles = set(df.columns) | {"indice_ixic"}
    faltan = [c for c in variables if c not in disponibles]
    if faltan:
        raise ValueError(f"Faltan variables de la versión base en los datos: {faltan}")
    conjunto = metadata_base.get("conjunto_elegido")
    if conjunto in settings.ml_featuresets:
        actuales = columnas_conjunto(df, conjunto, settings)
        if actuales != variables:
            logger.warning(
                "El conjunto %s con la configuración actual difiere de la versión base; "
                "se usan las variables de la versión base.",
                conjunto,
            )

    datos = preparar_dataset(df, variables, settings)
    X, y = datos[variables], datos[target]
    params = hiperparametros_base(metadata_base, alphas)
    modelos = {
        a: crear_modelo(params[a], a, settings.ml_seed, settings.ml_n_jobs).fit(X, y)
        for a in alphas
    }

    indices = df[df["ticker"].isin(settings.ml_train_tickers)]
    baseline = BaselineHistorico(
        alphas,
        settings.ml_horizon_days,
        settings.ml_baseline_window,
        settings.ml_baseline_min_obs,
    ).fit(indices, target)

    fechas = pd.DatetimeIndex(datos["fecha"])
    periodo = {
        "inicio": fechas.min().date().isoformat(),
        "fin": fechas.max().date().isoformat(),
        "n_fechas": int(fechas.nunique()),
        "n_filas": int(len(datos)),
        "filas_por_ticker": {str(k): int(v) for k, v in datos["ticker"].value_counts().items()},
    }
    logger.info(
        "Producción: %d variables, %d filas (%s a %s)",
        len(variables),
        periodo["n_filas"],
        periodo["inicio"],
        periodo["fin"],
    )
    return {
        "conjunto": conjunto,
        "variables": variables,
        "hiperparametros": params,
        "modelos": modelos,
        "baseline": baseline,
        "periodo": periodo,
        "X_train": X,
    }


def metadata_produccion(
    res: dict[str, Any],
    metadata_base: dict[str, Any],
    settings: Settings,
    extras: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Metadata de la versión de producción; las métricas son copia de la versión base."""
    alphas = settings.ml_quantiles
    base = str(metadata_base.get("version", settings.model_version_base_produccion))
    metadata = {
        "version": settings.model_version_produccion,
        "tipo": "produccion",
        "basado_en": base,
        "fecha_entrenamiento": datetime.now().isoformat(timespec="seconds"),
        "python": platform.python_version(),
        "target": settings.ml_target,
        "escala_target": "log-rendimiento; simple = exp(x) - 1",
        "cuantiles": alphas,
        "tickers_entrenamiento": settings.ml_train_tickers,
        "mapeo_etf_indice": settings.ml_etf_index_map,
        "conjunto": res["conjunto"],
        "variables": res["variables"],
        "variables_excluidas": metadata_base.get("variables_excluidas"),
        "hiperparametros_origen": f"copiados de {base} (sin Optuna)",
        "mejores_hiperparametros": {nombre_cuantil(a): res["hiperparametros"][a] for a in alphas},
        "periodo_entrenamiento": res["periodo"],
        "esquema_entrenamiento": (
            "un solo ajuste con todas las filas con target no nulo (incluye test y purga de "
            f"{base}); sin Optuna, sin walk-forward, sin evaluación en test"
        ),
        "baseline": {
            "origen": "reentrenado con todos los targets realizados",
            "tipo": "cuantiles históricos "
            + ("expansivos" if settings.ml_baseline_window is None else "móviles"),
            "ventana": settings.ml_baseline_window,
            "regla": "solo targets realizados: filas <= t-252 del mismo índice",
        },
        "metricas_reportadas": {
            "fuente": base,
            "nota": nota_metricas(settings.model_version_produccion, base),
            "periodo_test": (metadata_base.get("periodos") or {}).get("test"),
            "metricas_test": metadata_base.get("metricas_test"),
        },
    }
    metadata.update(extras or {})
    return metadata


def entrenar_kmeans_produccion(metadata_base: dict[str, Any], settings: Settings) -> dict:
    """Reentrena el K-Means con la misma configuración y el k elegido en la versión base."""
    from ml.train import entrenar_kmeans

    k = (metadata_base.get("kmeans") or {}).get("k_elegido") or settings.kmeans_k
    ajustes = settings.model_copy(update={"kmeans_k": k}) if k else settings
    km = entrenar_kmeans(ajustes)
    if k:
        km["razon"] = f"k={k} fijado igual que en la versión base (ver su justificación)."
    return km


def main() -> None:
    """Genera la versión de producción configurada a partir de la versión base."""
    from ml.montecarlo import construir_contexto, simular
    from ml.train import _figura_shap

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    inicio = time.perf_counter()
    settings = get_settings()
    base = settings.model_version_base_produccion
    version = settings.model_version_produccion
    if base == version:
        raise ValueError("La versión de producción debe ser distinta de la versión base.")
    metadata_base = cargar_metadata(directorio_version(settings, base))
    df = cargar_features(settings)
    res = entrenar_produccion(df, metadata_base, settings)

    version_dir = directorio_version(settings, version)
    version_dir.mkdir(parents=True, exist_ok=True)

    # Explicabilidad (no es métrica de desempeño): SHAP global del P50 en una muestra.
    X = res["X_train"]
    muestra = X.sample(min(settings.ml_shap_sample, len(X)), random_state=settings.ml_seed)
    tabla_shap = shap_global(res["modelos"][0.5], muestra)
    tabla_shap.to_csv(version_dir / "shap_global.csv", index=False)
    (version_dir / "shap_global.json").write_text(
        tabla_shap.to_json(orient="records", force_ascii=False, indent=2), encoding="utf-8"
    )
    _figura_shap(tabla_shap, version_dir / "shap_global.html")

    km = entrenar_kmeans_produccion(metadata_base, settings)
    km["tabla_k"].to_csv(version_dir / "kmeans_metricas.csv", index=False)
    km["asignacion"].to_csv(version_dir / "perfiles_riesgo.csv", index=False)

    ruta_macro = Path(settings.data_dir) / "processed" / "macro_disponible.parquet"
    macro = pd.read_parquet(ruta_macro) if ruta_macro.exists() else None
    contexto = construir_contexto(
        res["modelos"], res["baseline"], res["variables"], df, macro, settings
    )
    contexto.version = version
    ejemplos = {}
    for inst in ("SPY", "QQQ", settings.cetes_instrument):
        r = simular(10_000, 3, inst, settings=settings, contexto=contexto)
        ejemplos[inst] = {k: v for k, v in r.items() if k != "trayectorias"}

    guardar_artefactos(
        version_dir,
        {
            **{f"p{round(a * 100)}": res["modelos"][a] for a in settings.ml_quantiles},
            "kmeans": {
                "kmeans": km["kmeans"],
                "scaler": km["scaler"],
                "etiquetas": km["etiquetas"],
                "variables": clustering.VARIABLES,
            },
            "baseline": res["baseline"],
        },
    )
    extras = {
        "shap_top": tabla_shap.head(15),
        "shap_nota": "importancia SHAP sobre una muestra del entrenamiento; no es métrica",
        "kmeans": {
            "origen": f"reentrenado con la misma configuración que {base} y k fijo",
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
        "tiempo_entrenamiento_s": time.perf_counter() - inicio,
    }
    guardar_metadata(version_dir, metadata_produccion(res, metadata_base, settings, extras))
    claves = subir_a_s3(version_dir, settings)

    p = res["periodo"]
    print(f"\n=== Producción {version} (basada en {base}, conjunto {res['conjunto']}) ===")
    print(
        f"Entrenamiento: {p['inicio']} a {p['fin']} | {p['n_filas']} filas ({p['n_fechas']} fechas)"
    )
    print(f"K-Means k={km['k']}")
    print(km["asignacion"][["instrumento", "perfil"]].to_string(index=False))
    print("\n=== Monte Carlo 10 000, 3 años ===")
    for inst, r in ejemplos.items():
        print(
            f"{inst}: P10={r['p10']:.0f} P50={r['p50']:.0f} P90={r['p90']:.0f} "
            f"prob_perdida={r['prob_perdida']:.3f}"
        )
    print(f"\nArtefactos en {version_dir.resolve()} | S3: {len(claves)} archivos")


if __name__ == "__main__":
    main()
