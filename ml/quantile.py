"""LightGBM cuantílico: búsqueda con Optuna sobre walk-forward, ajuste final y SHAP.

Las observaciones diarias con target a 12 meses se traslapan casi por completo (dos
filas consecutivas comparten 251 de 252 días del rendimiento futuro), así que el número
efectivo de observaciones independientes es muy bajo. Por eso el espacio de búsqueda
fuerza modelos pequeños y regularizados: pocas hojas, muchas muestras por hoja,
submuestreo de filas y columnas, y penalización L2.
"""

import logging

import lightgbm as lgb
import numpy as np
import optuna
import pandas as pd

from ml.baseline import nombre_cuantil
from ml.metrics import ordenar_cuantiles, pinball_loss

logger = logging.getLogger(__name__)


def parametros_base(alpha: float, semilla: int, n_jobs: int) -> dict:
    """Parámetros fijos de LightGBM para regresión cuantílica."""
    return {
        "objective": "quantile",
        "alpha": alpha,
        "subsample_freq": 1,
        "random_state": semilla,
        "n_jobs": n_jobs,
        "verbose": -1,
    }


def sugerir_parametros(trial: optuna.Trial) -> dict:
    """Espacio de búsqueda regularizado (modelos pequeños)."""
    return {
        "n_estimators": trial.suggest_int("n_estimators", 50, 600, step=50),
        "learning_rate": trial.suggest_float("learning_rate", 0.005, 0.1, log=True),
        "num_leaves": trial.suggest_int("num_leaves", 3, 15),
        "max_depth": trial.suggest_int("max_depth", 2, 5),
        "min_child_samples": trial.suggest_int("min_child_samples", 200, 1500, step=50),
        "subsample": trial.suggest_float("subsample", 0.3, 0.8),
        "colsample_bytree": trial.suggest_float("colsample_bytree", 0.3, 0.9),
        "reg_lambda": trial.suggest_float("reg_lambda", 1e-2, 50.0, log=True),
        "min_split_gain": trial.suggest_float("min_split_gain", 0.0, 0.05),
    }


def crear_modelo(params: dict, alpha: float, semilla: int, n_jobs: int) -> lgb.LGBMRegressor:
    """Instancia un LGBMRegressor cuantílico."""
    return lgb.LGBMRegressor(**parametros_base(alpha, semilla, n_jobs), **params)


def predicciones_cv(
    params: dict,
    X: pd.DataFrame,
    y: pd.Series,
    folds: list[tuple[np.ndarray, np.ndarray]],
    alpha: float,
    semilla: int,
    n_jobs: int,
) -> tuple[np.ndarray, list[float]]:
    """Predicción fuera de muestra (NaN fuera de validación) y pinball por fold."""
    oof = np.full(len(y), np.nan)
    perdidas = []
    for idx_tr, idx_va in folds:
        modelo = crear_modelo(params, alpha, semilla, n_jobs)
        modelo.fit(X.iloc[idx_tr], y.iloc[idx_tr])
        pred = modelo.predict(X.iloc[idx_va])
        oof[idx_va] = pred
        perdidas.append(pinball_loss(y.iloc[idx_va].to_numpy(), pred, alpha))
    return oof, perdidas


def optimizar_cuantil(
    X: pd.DataFrame,
    y: pd.Series,
    folds: list[tuple[np.ndarray, np.ndarray]],
    alpha: float,
    n_trials: int,
    semilla: int,
    n_jobs: int,
) -> tuple[dict, float]:
    """Optuna (TPE con semilla) minimizando la pinball media de los folds walk-forward."""

    def objetivo(trial: optuna.Trial) -> float:
        params = sugerir_parametros(trial)
        _, perdidas = predicciones_cv(params, X, y, folds, alpha, semilla, n_jobs)
        return float(np.mean(perdidas))

    optuna.logging.set_verbosity(optuna.logging.WARNING)
    estudio = optuna.create_study(
        direction="minimize", sampler=optuna.samplers.TPESampler(seed=semilla)
    )
    estudio.optimize(objetivo, n_trials=n_trials, show_progress_bar=False)
    return dict(estudio.best_params), float(estudio.best_value)


def predecir_ordenado(modelos: dict[float, lgb.LGBMRegressor], X: pd.DataFrame) -> pd.DataFrame:
    """Predice todos los cuantiles y los ordena por fila (P10 <= P50 <= P90)."""
    alphas = sorted(modelos)
    crudas = np.column_stack([modelos[a].predict(X) for a in alphas])
    ordenadas = ordenar_cuantiles(crudas)
    return pd.DataFrame(ordenadas, columns=[nombre_cuantil(a) for a in alphas], index=X.index)


def shap_global(modelo: lgb.LGBMRegressor, X: pd.DataFrame) -> pd.DataFrame:
    """Importancia global: media de |SHAP| por variable, de mayor a menor."""
    import shap

    valores = shap.TreeExplainer(modelo).shap_values(X)
    tabla = pd.DataFrame(
        {"variable": X.columns, "mean_abs_shap": np.abs(valores).mean(axis=0)}
    ).sort_values("mean_abs_shap", ascending=False, ignore_index=True)
    total = tabla["mean_abs_shap"].sum()
    tabla["proporcion"] = tabla["mean_abs_shap"] / total if total > 0 else 0.0
    return tabla


def shap_prediccion(modelo: lgb.LGBMRegressor, fila: pd.DataFrame) -> pd.DataFrame:
    """Contribución SHAP de cada variable a UNA predicción (para explicar al usuario)."""
    import shap

    explicador = shap.TreeExplainer(modelo)
    valores = np.asarray(explicador.shap_values(fila))[0]
    tabla = pd.DataFrame(
        {"variable": fila.columns, "valor": fila.iloc[0].to_numpy(), "shap": valores}
    )
    tabla["valor_base"] = float(np.ravel(explicador.expected_value)[0])
    return tabla.reindex(tabla["shap"].abs().sort_values(ascending=False).index).reset_index(
        drop=True
    )
