"""Monte Carlo: monotonía, probabilidad de pérdida, CETES, plazo fraccionario y semilla."""

import math

import numpy as np
import pytest

from ml.montecarlo import (
    ContextoMC,
    malla_tiempo,
    muestrear_split_normal,
    parametros_split_normal,
    simular,
    simular_cetes,
    simular_desde_cuantiles,
)

Q_MODELO = {"q10": -0.15, "q50": 0.08, "q90": 0.25}
Q_BASE = {"q10": -0.18, "q50": 0.09, "q90": 0.28}


@pytest.fixture
def contexto() -> ContextoMC:
    return ContextoMC(
        cuantiles_modelo={"^GSPC": Q_MODELO, "^IXIC": {"q10": -0.25, "q50": 0.1, "q90": 0.35}},
        cuantiles_base={"^GSPC": Q_BASE, "^IXIC": Q_BASE},
        tasa_cetes=7.0,
        inflacion_anual=0.04,
    )


def test_split_normal_reproduce_cuantiles():
    params = parametros_split_normal(Q_MODELO)
    x = muestrear_split_normal(params, 200_000, np.random.default_rng(0))
    q = np.quantile(x, [0.1, 0.5, 0.9])
    assert np.allclose(q, [Q_MODELO["q10"], Q_MODELO["q50"], Q_MODELO["q90"]], atol=0.005)


def test_malla_tiempo_fraccionaria():
    assert malla_tiempo(3) == [0.0, 1.0, 2.0, 3.0]
    assert malla_tiempo(2.5) == [0.0, 1.0, 2.0, 2.5]
    assert malla_tiempo(0.5) == [0.0, 0.5]


@pytest.mark.parametrize("plazo", [0.5, 1, 3, 4.25])
def test_simulacion_monotona_y_probabilidad(plazo):
    r = simular_desde_cuantiles(10_000, plazo, Q_MODELO, Q_BASE, 5000, 1)
    assert r["p10"] <= r["p50"] <= r["p90"]
    assert 0.0 <= r["prob_perdida"] <= 1.0
    tray = r["trayectorias"]
    assert tray["t"][-1] == pytest.approx(plazo)
    assert all(a <= b <= c for a, b, c in zip(tray["p10"], tray["p50"], tray["p90"], strict=True))
    assert tray["p50"][0] == pytest.approx(10_000)
    assert len(tray["muestras"]) == 50


def test_reproducible_con_semilla():
    a = simular_desde_cuantiles(10_000, 3, Q_MODELO, Q_BASE, 2000, 42)
    b = simular_desde_cuantiles(10_000, 3, Q_MODELO, Q_BASE, 2000, 42)
    c = simular_desde_cuantiles(10_000, 3, Q_MODELO, Q_BASE, 2000, 43)
    assert a == b
    assert a["p50"] != c["p50"]


def test_cetes_sin_perdida_nominal():
    r = simular_cetes(10_000, 2.5, 7.0, inflacion_anual=0.1)
    esperado = 10_000 * (1 + 0.07 * 28 / 360) ** (365 * 2.5 / 28)
    assert r["p50"] == pytest.approx(esperado)
    assert r["p10"] == r["p50"] == r["p90"] > 10_000
    assert r["prob_perdida"] == 0.0
    assert r["perdida_real_vs_inflacion"] is True  # inflación 10 % > tasa 7 %
    assert r["trayectorias"]["p50"] == sorted(r["trayectorias"]["p50"])


def test_simular_mapea_etf_y_cetes(contexto, settings):
    spy = simular(10_000, 3, "SPY", n_sims=3000, semilla=5, settings=settings, contexto=contexto)
    gspc = simular(10_000, 3, "^GSPC", n_sims=3000, semilla=5, settings=settings, contexto=contexto)
    assert spy["indice"] == "^GSPC"
    assert spy["p50"] == gspc["p50"]
    assert spy["cuantiles_anio1_simple"]["q50"] == pytest.approx(math.expm1(0.08))
    qqq = simular(10_000, 3, "QQQ", n_sims=3000, semilla=5, settings=settings, contexto=contexto)
    assert qqq["indice"] == "^IXIC"
    assert qqq["p90"] - qqq["p10"] > spy["p90"] - spy["p10"]
    cetes = simular(10_000, 1, "cetes28", settings=settings, contexto=contexto)
    assert cetes["prob_perdida"] == 0.0 and cetes["indice"] is None
    with pytest.raises(ValueError):
        simular(10_000, 1, "XYZ", settings=settings, contexto=contexto)
    with pytest.raises(ValueError):
        simular(-1, 1, "SPY", settings=settings, contexto=contexto)


def test_nota_moneda_distinta_cetes_vs_etf(contexto, settings):
    spy = simular(10_000, 3, "SPY", n_sims=500, settings=settings, contexto=contexto)
    cetes = simular(10_000, 3, "CETES28", settings=settings, contexto=contexto)
    for r in (spy, cetes):
        assert isinstance(r["nota_moneda"], str) and r["nota_moneda"]
    assert spy["nota_moneda"] != cetes["nota_moneda"]
    assert "USD" in spy["nota_moneda"] and "dividendos" in spy["nota_moneda"]
    assert "MXN" in cetes["nota_moneda"]
