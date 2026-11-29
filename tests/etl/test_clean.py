"""Pruebas de limpieza de mercado/FRED y detección de atípicos."""

import numpy as np
import pandas as pd

from etl.clean import clean_fred, clean_market, flag_outliers


def test_clean_market_tipos_duplicados_y_nulos() -> None:
    crudo = pd.DataFrame(
        {
            "ticker": "X",
            "fecha": pd.to_datetime(
                ["2020-01-03", "2020-01-02", "2020-01-02", "2020-01-06", "2020-01-07"]
            ).tz_localize("America/New_York"),
            "open": [1.0, np.nan, 1.1, 1.2, 1.3],
            "high": [1.0, 1.0, 1.1, 1.2, 1.3],
            "low": [1.0, 1.0, 1.1, 1.2, 1.3],
            "close": [1.0, 1.0, 1.1, np.nan, -1.0],
            "volume": [10, 10, 10, 10, 10],
        }
    )
    df, reporte = clean_market(crudo)
    assert df.index.tz is None and df.index.is_monotonic_increasing
    assert df.index.tolist() == [pd.Timestamp("2020-01-02"), pd.Timestamp("2020-01-03")]
    assert df.loc["2020-01-02", "close"] == 1.1  # duplicado: se queda el último
    assert reporte["nulos_antes"] == 2
    assert reporte["nulos_despues"] == 0
    assert reporte["duplicados"] == 1
    assert reporte["filas_descartadas"] == 2  # close nulo y close <= 0


def test_clean_market_rellena_ohl_con_close_del_dia() -> None:
    crudo = pd.DataFrame(
        {"fecha": ["2020-01-02"], "open": [np.nan], "high": [2.0], "low": [1.0], "close": [1.5]}
    )
    df, _ = clean_market(crudo)
    assert df.loc["2020-01-02", "open"] == 1.5


def test_clean_fred_descarta_nulos() -> None:
    crudo = pd.DataFrame(
        {"fecha": pd.to_datetime(["2020-01-01", "2020-01-02"]), "valor": [1.5, np.nan]}
    )
    serie, reporte = clean_fred(crudo, "us10y")
    assert len(serie) == 1 and reporte["nulos_antes"] == 1 and reporte["nulos_despues"] == 0


def test_flag_outliers_marca_choque_sin_borrarlo() -> None:
    rng = np.random.default_rng(0)
    x = pd.Series(rng.normal(0, 0.01, 400), index=pd.bdate_range("2020-01-01", periods=400))
    x.iloc[300] = -0.20
    atipico, winsor = flag_outliers(x, ventana=252, k=5.0)
    assert bool(atipico.iloc[300])
    assert x.iloc[300] == -0.20  # el dato original no se modifica
    assert winsor.iloc[300] > -0.20
    assert atipico.iloc[:100].sum() == 0  # sin historia suficiente no se marca


def test_flag_outliers_no_usa_futuro() -> None:
    rng = np.random.default_rng(1)
    x = pd.Series(rng.normal(0, 0.01, 400))
    a1, w1 = flag_outliers(x)
    x2 = x.copy()
    x2.iloc[301:] = 5.0
    a2, w2 = flag_outliers(x2)
    pd.testing.assert_series_equal(a1.iloc[:301], a2.iloc[:301])
    pd.testing.assert_series_equal(w1.iloc[:301], w2.iloc[:301])
