"""Variables técnicas de corto plazo y relativas entre índices: sin look-ahead."""

import numpy as np
import pandas as pd
import pytest

from etl.features import (
    add_cross_index_features,
    build_features,
    build_technical_features,
    rsi_wilder,
)

CORTE = pd.Timestamp("2016-09-30")
TECNICAS = ["ret_1w", "ret_2w", "rsi_14", "dist_sma20", "vol_1w", "ratio_vol_1m_12m", "z_ret_1m"]
CRUZADAS = ["corr_63d", "beta_63d", "ret_rel_1m", "ret_rel_3m"]


def _precios(semilla: int, n: int = 900) -> pd.DataFrame:
    rng = np.random.default_rng(semilla)
    fechas = pd.bdate_range("2015-01-01", periods=n)
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.01, n)))
    return pd.DataFrame(
        {"open": close, "high": close, "low": close, "close": close, "volume": 1.0},
        index=pd.DatetimeIndex(fechas, name="fecha"),
    )


def _alterar_futuro(precios: pd.DataFrame, factor: np.ndarray) -> pd.DataFrame:
    out = precios.copy()
    futuro = out.index > CORTE
    for c in ("open", "high", "low", "close"):
        out.loc[futuro, c] = out.loc[futuro, c].to_numpy() * factor[: futuro.sum()]
    return out


def test_tecnicas_sin_look_ahead():
    precios = _precios(1)
    base = build_technical_features(precios["close"])
    rng = np.random.default_rng(9)
    alterado = _alterar_futuro(precios, np.exp(rng.normal(0, 0.05, len(precios))))
    nueva = build_technical_features(alterado["close"])
    assert list(base.columns) == TECNICAS
    pd.testing.assert_frame_equal(base.loc[:CORTE], nueva.loc[:CORTE])
    assert not base.loc[CORTE:].iloc[30:].equals(nueva.loc[CORTE:].iloc[30:])


def test_tecnicas_valores():
    precios = _precios(2)
    close = precios["close"]
    f = build_technical_features(close)
    t = close.index[400]
    assert f.loc[t, "ret_1w"] == pytest.approx(np.log(close.loc[t] / close.shift(5).loc[t]))
    assert f.loc[t, "dist_sma20"] == pytest.approx(close.loc[t] / close.iloc[381:401].mean() - 1.0)
    rsi = f["rsi_14"].dropna()
    assert ((rsi >= 0) & (rsi <= 100)).all()
    # Precio siempre al alza -> RSI 100; siempre a la baja -> RSI 0.
    sube = pd.Series(np.exp(np.arange(60) * 0.01))
    assert rsi_wilder(sube).iloc[-1] == pytest.approx(100.0)
    assert rsi_wilder(1 / sube).iloc[-1] == pytest.approx(0.0)


def test_tabla_incluye_tecnicas(settings):
    tabla = build_features(_precios(3), pd.DataFrame(), settings, ticker="X")
    assert set(TECNICAS) <= set(tabla.columns)
    assert tabla.columns[-1].startswith("target_")


def test_cruzadas_sin_look_ahead_y_simetria(settings):
    a, b = _precios(4), _precios(5)
    pares = {"A": "B", "B": "A"}

    def tablas(pa, pb):
        return add_cross_index_features(
            {
                "A": build_features(pa, pd.DataFrame(), settings, "A"),
                "B": build_features(pb, pd.DataFrame(), settings, "B"),
            },
            pares,
        )

    base = tablas(a, b)
    rng = np.random.default_rng(3)
    alt = tablas(
        _alterar_futuro(a, np.exp(rng.normal(0, 0.05, len(a)))),
        _alterar_futuro(b, np.exp(rng.normal(0, 0.05, len(b)))),
    )
    for k in ("A", "B"):
        assert set(CRUZADAS) <= set(base[k].columns)
        pd.testing.assert_frame_equal(base[k].loc[:CORTE, CRUZADAS], alt[k].loc[:CORTE, CRUZADAS])
        # Los targets siguen al final de la tabla.
        assert base[k].columns[-1].startswith("target_")
    ta, tb = base["A"], base["B"]
    assert np.allclose(ta["ret_rel_1m"].dropna(), -tb["ret_rel_1m"].dropna())
    assert np.allclose(ta["corr_63d"].dropna(), tb["corr_63d"].dropna())
    t = ta.index[500]
    ra, rb = np.log(a["close"]).diff(), np.log(b["close"]).diff()
    beta = ra.iloc[438:501].cov(rb.iloc[438:501]) / rb.iloc[438:501].var()
    assert ta.loc[t, "beta_63d"] == pytest.approx(beta)


def test_cruzadas_sin_par_quedan_nan(settings):
    tablas = add_cross_index_features(
        {"A": build_features(_precios(6), pd.DataFrame(), settings, "A")}, {"A": "B"}
    )
    assert tablas["A"][CRUZADAS].isna().all().all()
