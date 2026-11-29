"""LightGBM cuantílico: orden de cuantiles, reproducibilidad de Optuna y SHAP."""

import numpy as np
import pandas as pd

from ml.data import folds_por_fecha
from ml.quantile import (
    crear_modelo,
    optimizar_cuantil,
    predecir_ordenado,
    shap_global,
    shap_prediccion,
)

PARAMS = {"n_estimators": 30, "num_leaves": 4, "min_child_samples": 20, "learning_rate": 0.1}


def _datos(n: int = 1200) -> tuple[pd.DataFrame, pd.Series, pd.DatetimeIndex]:
    rng = np.random.default_rng(3)
    X = pd.DataFrame({"x1": rng.normal(size=n), "x2": rng.normal(size=n)})
    y = pd.Series(0.5 * X["x1"] + rng.normal(scale=0.5 + 0.3 * np.abs(X["x2"]), size=n))
    return X, y, pd.bdate_range("2010-01-01", periods=n)


def test_predicciones_ordenadas():
    X, y, _ = _datos()
    modelos = {a: crear_modelo(PARAMS, a, 0, 1).fit(X, y) for a in (0.1, 0.5, 0.9)}
    pred = predecir_ordenado(modelos, X)
    assert list(pred.columns) == ["q10", "q50", "q90"]
    assert (pred["q10"] <= pred["q50"]).all() and (pred["q50"] <= pred["q90"]).all()


def test_optuna_reproducible_con_semilla():
    X, y, fechas = _datos()
    folds = folds_por_fecha(fechas, n_splits=2, gap=50, test_size=200)
    r1 = optimizar_cuantil(X, y, folds, 0.9, n_trials=2, semilla=7, n_jobs=1)
    r2 = optimizar_cuantil(X, y, folds, 0.9, n_trials=2, semilla=7, n_jobs=1)
    assert r1 == r2
    assert r1[1] > 0


def test_shap_global_y_por_prediccion():
    X, y, _ = _datos()
    modelo = crear_modelo(PARAMS, 0.5, 0, 1).fit(X, y)
    tabla = shap_global(modelo, X.iloc[:300])
    assert set(tabla["variable"]) == {"x1", "x2"}
    assert tabla["variable"].iloc[0] == "x1"
    assert (tabla["mean_abs_shap"] >= 0).all()
    assert np.isclose(tabla["proporcion"].sum(), 1.0)
    local = shap_prediccion(modelo, X.iloc[[0]])
    # Aditividad de SHAP: valor base + contribuciones = predicción.
    total = local["valor_base"].iloc[0] + local["shap"].sum()
    assert np.isclose(total, modelo.predict(X.iloc[[0]])[0], atol=1e-6)
