"""Baseline de cuantiles históricos: solo usa targets ya realizados en t."""

import numpy as np
import pandas as pd

from ml.baseline import BaselineHistorico, cuantiles_historicos

H = 252


def _serie(n: int = 1500, semilla: int = 1) -> pd.Series:
    rng = np.random.default_rng(semilla)
    fechas = pd.bdate_range("2001-01-01", periods=n)
    y = pd.Series(rng.normal(0.07, 0.15, n), index=fechas)
    y.iloc[-H:] = np.nan  # el futuro de las últimas filas aún no existe
    return y


def test_baseline_igual_a_cuantil_de_targets_realizados():
    y = _serie()
    tabla = cuantiles_historicos(y, [0.1, 0.5, 0.9], H, None, min_obs=50)
    for i in (400, 800, 1499):
        esperado = np.quantile(y.iloc[: i - H + 1].dropna(), 0.5)
        assert np.isclose(tabla["q50"].iloc[i], esperado)


def test_baseline_sin_look_ahead():
    y = _serie()
    i = 900
    base = cuantiles_historicos(y, [0.1, 0.5, 0.9], H, None, 50).iloc[i]
    alterada = y.copy()
    alterada.iloc[i - H + 1 :] = 99.0  # targets aún NO realizados en t = i
    nueva = cuantiles_historicos(alterada, [0.1, 0.5, 0.9], H, None, 50).iloc[i]
    pd.testing.assert_series_equal(base, nueva)
    # El target de la fila i - H sí se realizó en t = i: cambiarlo puede mover el baseline.
    alterada2 = y.copy()
    alterada2.iloc[i - H] = 99.0
    cambio = cuantiles_historicos(alterada2, [0.9], H, None, 50).iloc[i]["q90"]
    assert cambio != base["q90"]


def test_baseline_ventana_movil_y_min_obs():
    y = _serie()
    tabla = cuantiles_historicos(y, [0.5], H, ventana=100, min_obs=100)
    assert tabla["q50"].iloc[: H + 99].isna().all()
    i = 700
    assert np.isclose(tabla["q50"].iloc[i], np.quantile(y.iloc[i - H - 99 : i - H + 1], 0.5))


def test_baseline_por_ticker_y_actuales():
    y1, y2 = _serie(semilla=1), _serie(semilla=2) + 0.5
    df = pd.concat(
        [
            pd.DataFrame({"ticker": "A", "target": y1}),
            pd.DataFrame({"ticker": "B", "target": y2}),
        ]
    )
    b = BaselineHistorico([0.1, 0.5, 0.9], H, None, 50).fit(df, "target")
    filas = pd.DataFrame({"fecha": [y1.index[900], y2.index[900]], "ticker": ["A", "B"]})
    pred = b.predecir_filas(filas)
    assert pred.loc[1, "q50"] > pred.loc[0, "q50"] + 0.3
    actuales = b.cuantiles_actuales("A")
    assert np.isclose(actuales["q50"], np.quantile(y1.dropna(), 0.5))
    assert actuales["q10"] <= actuales["q50"] <= actuales["q90"]
