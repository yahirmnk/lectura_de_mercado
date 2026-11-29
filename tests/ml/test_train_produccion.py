"""Modelo de producción: reutiliza variables e hiperparámetros de la versión base."""

import copy
from pathlib import Path

import pytest

from ml.montecarlo import cargar_contexto, simular
from ml.registry import directorio_version, guardar_artefactos, guardar_metadata
from ml.train_produccion import entrenar_produccion, hiperparametros_base, metadata_produccion

VARIABLES = ["ret_12m", "vol_1m", "cetes28", "indice_ixic"]
PARAMS = {
    "q10": {"n_estimators": 20, "learning_rate": 0.05, "num_leaves": 3, "min_child_samples": 50},
    "q50": {"n_estimators": 15, "learning_rate": 0.03, "num_leaves": 4, "min_child_samples": 60},
    "q90": {"n_estimators": 10, "learning_rate": 0.02, "num_leaves": 5, "min_child_samples": 70},
}


@pytest.fixture
def metadata_v1() -> dict:
    """Metadata sintética de la versión base (v1) evaluada."""
    return {
        "version": "v1",
        "conjunto_elegido": "B",
        "variables": VARIABLES,
        "variables_excluidas": ["close"],
        "mejores_hiperparametros": copy.deepcopy(PARAMS),
        "periodos": {"test": {"inicio": "2005-01-01", "fin": "2006-01-01"}},
        "metricas_test": {"modelo": {"global": {"rmse_log": 0.1}}, "baseline": {"global": {}}},
        "kmeans": {"k_elegido": 3},
    }


@pytest.fixture
def ajustes(settings):
    return settings.model_copy(
        update={"model_version_produccion": "v2", "model_version_base_produccion": "v1"}
    )


def test_reutiliza_hiperparametros_y_todas_las_filas(apilado, metadata_v1, ajustes):
    res = entrenar_produccion(apilado, metadata_v1, ajustes)
    assert res["variables"] == VARIABLES
    assert list(res["X_train"].columns) == VARIABLES
    for a, nombre in ((0.1, "q10"), (0.5, "q50"), (0.9, "q90")):
        p = res["modelos"][a].get_params()
        assert p["alpha"] == a and p["objective"] == "quantile"
        for k, v in PARAMS[nombre].items():
            assert p[k] == v
    # Todas las filas con target y variables completas (sin partición train/test).
    completas = apilado[["ret_12m", "vol_1m", "cetes28", "target_ret_12m"]].dropna()
    assert res["periodo"]["n_filas"] == len(completas)
    assert res["periodo"]["fin"] == completas.index.max().date().isoformat()


def test_hiperparametros_faltantes(metadata_v1):
    metadata_v1["mejores_hiperparametros"].pop("q90")
    with pytest.raises(ValueError):
        hiperparametros_base(metadata_v1, [0.1, 0.5, 0.9])


def test_metadata_produccion_y_carga_desde_disco(apilado, metadata_v1, ajustes):
    res = entrenar_produccion(apilado, metadata_v1, ajustes)
    meta = metadata_produccion(res, metadata_v1, ajustes)
    assert meta["version"] == "v2" and meta["tipo"] == "produccion"
    assert meta["basado_en"] == "v1"
    assert meta["metricas_reportadas"]["fuente"] == "v1"
    assert "no tiene métricas fuera de muestra" in meta["metricas_reportadas"]["nota"]
    assert meta["metricas_reportadas"]["metricas_test"] == metadata_v1["metricas_test"]
    assert meta["mejores_hiperparametros"] == PARAMS
    assert "metricas_test" not in meta

    # Guardar v2 y cargarla desde disco como lo haría la API.
    carpeta = directorio_version(ajustes, "v2")
    modelos = {f"p{round(a * 100)}": m for a, m in res["modelos"].items()}
    guardar_artefactos(carpeta, {**modelos, "baseline": res["baseline"]})
    guardar_metadata(carpeta, meta)
    procesado = Path(ajustes.data_dir) / "processed"
    procesado.mkdir(parents=True, exist_ok=True)
    apilado.to_parquet(procesado / "features_all.parquet")
    ctx = cargar_contexto(ajustes)
    assert ctx.version == "v2"
    r = simular(10_000, 2, "SPY", n_sims=500, settings=ajustes, contexto=ctx)
    assert r["version_modelo"] == "v2" and r["p10"] <= r["p50"] <= r["p90"]
