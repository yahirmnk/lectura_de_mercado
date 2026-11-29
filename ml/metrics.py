"""Métricas de evaluación: puntuales (sobre P50) y probabilísticas (cuantiles)."""

import numpy as np
import pandas as pd


def pinball_loss(y: np.ndarray, q: np.ndarray, alpha: float) -> float:
    """Pérdida pinball media del cuantil `alpha`: mean(max(a*(y-q), (a-1)*(y-q)))."""
    diff = np.asarray(y, dtype=float) - np.asarray(q, dtype=float)
    return float(np.mean(np.maximum(alpha * diff, (alpha - 1.0) * diff)))


def rmse(y: np.ndarray, pred: np.ndarray) -> float:
    """Raíz del error cuadrático medio."""
    diff = np.asarray(y, dtype=float) - np.asarray(pred, dtype=float)
    return float(np.sqrt(np.mean(diff**2)))


def r2(y: np.ndarray, pred: np.ndarray) -> float:
    """Coeficiente de determinación (puede ser negativo si es peor que la media)."""
    y = np.asarray(y, dtype=float)
    ss_res = float(np.sum((y - np.asarray(pred, dtype=float)) ** 2))
    ss_tot = float(np.sum((y - y.mean()) ** 2))
    return float(1.0 - ss_res / ss_tot) if ss_tot > 0 else float("nan")


def cobertura(y: np.ndarray, bajo: np.ndarray, alto: np.ndarray) -> float:
    """Fracción de observaciones dentro de [bajo, alto] (ideal 0.8 para P10-P90)."""
    y = np.asarray(y, dtype=float)
    return float(np.mean((y >= np.asarray(bajo)) & (y <= np.asarray(alto))))


def ordenar_cuantiles(preds: np.ndarray) -> np.ndarray:
    """Ordena por fila las predicciones (n, k) para garantizar P10 <= P50 <= P90."""
    return np.sort(np.asarray(preds, dtype=float), axis=1)


def metricas_cuantiles(
    y_log: np.ndarray, preds_log: pd.DataFrame, alphas: list[float]
) -> dict[str, float]:
    """Métricas completas en escala log y simple.

    `preds_log` tiene columnas `q10`, `q50`, `q90` (log-rendimientos). Los cuantiles
    son invariantes ante exp(x)-1 (transformación monótona), así que en escala simple
    basta con transformar cada cuantil.
    """
    y_log = np.asarray(y_log, dtype=float)
    y_simple = np.expm1(y_log)
    nombres = [f"q{round(a * 100)}" for a in alphas]
    bajo, med, alto = (preds_log[n].to_numpy() for n in (nombres[0], "q50", nombres[-1]))
    out: dict[str, float] = {"n": int(len(y_log))}
    out["rmse_log"] = rmse(y_log, med)
    out["r2_log"] = r2(y_log, med)
    out["rmse_simple"] = rmse(y_simple, np.expm1(med))
    out["r2_simple"] = r2(y_simple, np.expm1(med))
    perdidas = []
    for a, n in zip(alphas, nombres, strict=True):
        p = pinball_loss(y_log, preds_log[n].to_numpy(), a)
        out[f"pinball_{n}"] = p
        out[f"pinball_{n}_simple"] = pinball_loss(y_simple, np.expm1(preds_log[n].to_numpy()), a)
        perdidas.append(p)
    out["pinball_media"] = float(np.mean(perdidas))
    out["cobertura_p10_p90"] = cobertura(y_log, bajo, alto)
    out["ancho_medio_log"] = float(np.mean(alto - bajo))
    out["ancho_medio_simple"] = float(np.mean(np.expm1(alto) - np.expm1(bajo)))
    return out
