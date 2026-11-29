"""Pinball loss, cobertura, orden de cuantiles y métricas puntuales."""

import numpy as np
import pandas as pd

from ml.metrics import cobertura, metricas_cuantiles, ordenar_cuantiles, pinball_loss, r2, rmse


def test_pinball_valores_conocidos():
    y = np.array([1.0, 2.0, 3.0])
    q = np.array([2.0, 2.0, 2.0])
    # alpha=0.9: (0.1*1 + 0 + 0.9*1) / 3
    assert np.isclose(pinball_loss(y, q, 0.9), (0.1 + 0.9) / 3)
    assert np.isclose(pinball_loss(y, q, 0.5), 1.0 / 3)
    assert pinball_loss(y, y, 0.1) == 0.0


def test_pinball_minimo_en_cuantil_empirico():
    y = np.random.default_rng(0).normal(size=5000)
    mejor = pinball_loss(y, np.full_like(y, np.quantile(y, 0.9)), 0.9)
    for otro in (np.quantile(y, 0.5), np.quantile(y, 0.99)):
        assert mejor < pinball_loss(y, np.full_like(y, otro), 0.9)


def test_cobertura_y_orden():
    y = np.array([0.0, 1.0, 2.0, 3.0])
    assert cobertura(y, np.full(4, 0.5), np.full(4, 2.5)) == 0.5
    crudas = np.array([[0.3, 0.1, 0.2], [0.0, 0.5, 0.4]])
    ordenadas = ordenar_cuantiles(crudas)
    assert (np.diff(ordenadas, axis=1) >= 0).all()
    assert np.allclose(ordenadas[0], [0.1, 0.2, 0.3])


def test_rmse_r2():
    y = np.array([1.0, 2.0, 3.0])
    assert rmse(y, y) == 0.0
    assert r2(y, y) == 1.0
    assert np.isclose(r2(y, np.full(3, 2.0)), 0.0)


def test_metricas_cuantiles_cobertura_normal():
    rng = np.random.default_rng(1)
    y = rng.normal(0.05, 0.1, 20000)
    n = len(y)
    preds = pd.DataFrame(
        {
            "q10": np.full(n, 0.05 - 0.1 * 1.2816),
            "q50": np.full(n, 0.05),
            "q90": np.full(n, 0.05 + 0.1 * 1.2816),
        }
    )
    m = metricas_cuantiles(y, preds, [0.1, 0.5, 0.9])
    assert abs(m["cobertura_p10_p90"] - 0.8) < 0.02
    assert m["ancho_medio_simple"] > 0
    assert {"rmse_log", "r2_simple", "pinball_q10", "pinball_media"} <= set(m)
