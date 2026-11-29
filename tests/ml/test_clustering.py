"""K-Means de perfiles de riesgo con datos sintéticos."""

import numpy as np
import pandas as pd

from ml.clustering import (
    VARIABLES,
    ajustar_perfiles,
    construir_observaciones,
    elegir_k,
    evaluar_k,
    indice_cetes,
    k_codo,
)


def _precios(vol: float, semilla: int, n: int = 2200) -> pd.Series:
    rng = np.random.default_rng(semilla)
    fechas = pd.bdate_range("2000-01-03", periods=n)
    return pd.Series(100 * np.exp(np.cumsum(rng.normal(0.0003, vol, n))), index=fechas)


def test_indice_cetes_capitaliza_tasa():
    tasa = pd.Series([7.2, 7.2], index=pd.to_datetime(["2020-01-01", "2020-12-31"]))
    idx = indice_cetes(tasa)
    assert idx.is_monotonic_increasing
    assert idx.iloc[-1] / idx.iloc[0] - 1 > 0.07


def test_perfiles_cetes_conservador(settings):
    precios = {"BAJA": _precios(0.008, 1), "ALTA": _precios(0.025, 2)}
    cetes = pd.Series(7.0, index=pd.date_range("1999-01-05", "2010-12-31", freq="W-TUE"))
    s = settings.model_copy(update={"kmeans_window_days": 252, "kmeans_step_days": 21})
    obs = construir_observaciones(precios, cetes, s)
    assert set(obs["instrumento"]) == {"BAJA", "ALTA", s.cetes_instrument}
    assert not obs[VARIABLES].isna().any().any()
    ct = obs[obs["instrumento"] == s.cetes_instrument]
    assert (ct["drawdown_maximo"] == 0).all() and (ct["sharpe"] == 0).all()
    assert (obs["drawdown_maximo"] <= 0).all()

    X = (obs[VARIABLES] - obs[VARIABLES].mean()) / obs[VARIABLES].std()
    tabla = evaluar_k(X.to_numpy(), [2, 3, 4], 0)
    assert list(tabla["k"]) == [2, 3, 4]
    assert tabla["inercia"].is_monotonic_decreasing
    assert tabla["silueta"].between(-1, 1).all() and (tabla["davies_bouldin"] > 0).all()
    k, razon = elegir_k(tabla)
    assert k in (2, 3, 4) and "Silueta" in razon
    assert k_codo(tabla) in (2, 3, 4)

    r = ajustar_perfiles(obs, 3, 0)
    asig = r["asignacion"].set_index("instrumento")
    assert asig.loc[s.cetes_instrument, "perfil"] == "conservador"
    assert set(r["etiquetas"].values()) == {"conservador", "moderado", "agresivo"}
    vol = r["centroides"].set_index("perfil")["volatilidad_anual"]
    assert vol["conservador"] < vol["moderado"] < vol["agresivo"]
