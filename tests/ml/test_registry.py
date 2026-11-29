"""Serialización de artefactos y metadata.json."""

import json

import numpy as np
import pandas as pd

from ml.baseline import BaselineHistorico
from ml.quantile import crear_modelo
from ml.registry import (
    cargar_artefactos,
    directorio_version,
    guardar_artefactos,
    guardar_metadata,
    subir_a_s3,
)


def test_roundtrip_artefactos_y_metadata(settings):
    rng = np.random.default_rng(0)
    X = pd.DataFrame({"a": rng.normal(size=300), "b": rng.normal(size=300)})
    y = X["a"] + rng.normal(size=300)
    modelo = crear_modelo({"n_estimators": 10, "min_child_samples": 20}, 0.5, 0, 1).fit(X, y)
    serie = pd.Series(rng.normal(size=600), index=pd.bdate_range("2010-01-01", periods=600))
    baseline = BaselineHistorico([0.1, 0.5, 0.9]).fit(
        pd.DataFrame({"ticker": "^GSPC", "t": serie}), "t"
    )
    carpeta = directorio_version(settings)
    guardar_artefactos(carpeta, {"p50": modelo, "baseline": baseline})
    metadata = {
        "version": settings.model_version,
        "fecha": pd.Timestamp("2026-11-28"),
        "n": np.int64(3),
        "metrica": np.float64(0.25),
        "nan": float("nan"),
        "tabla": pd.DataFrame({"k": [2, 3], "silueta": [0.5, 0.4]}),
        "variables": ["a", "b"],
    }
    guardar_metadata(carpeta, metadata)

    crudo = json.loads((carpeta / "metadata.json").read_text(encoding="utf-8"))
    assert crudo["fecha"].startswith("2026-11-28")
    assert crudo["n"] == 3 and crudo["nan"] is None
    assert crudo["tabla"][1] == {"k": 3, "silueta": 0.4}

    art = cargar_artefactos(carpeta)
    assert np.allclose(art["p50"].predict(X), modelo.predict(X))
    assert art["baseline"].cuantiles_actuales("^GSPC") == baseline.cuantiles_actuales("^GSPC")
    assert art["metadata"]["variables"] == ["a", "b"]
    assert carpeta.name == "test"


def test_s3_desactivado_no_sube(settings, tmp_path):
    (tmp_path / "v").mkdir()
    (tmp_path / "v" / "metadata.json").write_text("{}", encoding="utf-8")
    assert subir_a_s3(tmp_path / "v", settings) == []
