"""Pruebas del backtest de estrategia (sintéticas, sin red ni archivos reales)."""

import numpy as np
import pandas as pd
import pytest

from ml import estrategia as est


def _settings(settings, **cambios):
    """Copia de la configuración de prueba con cambios."""
    base = {
        "estrategia_min_filas_train": 100,
        "estrategia_reentreno_meses": 6,
        "ml_n_jobs": 1,
        "estrategia_hiperparametros": {
            "n_estimators": 20,
            "learning_rate": 0.1,
            "num_leaves": 4,
            "max_depth": 2,
            "min_child_samples": 50,
        },
    }
    return settings.model_copy(update=base | cambios)


@pytest.fixture
def df_estrategia(apilado, settings) -> pd.DataFrame:
    """Datos apilados con las variables técnicas y el target a 3 meses."""
    rng = np.random.default_rng(1)
    partes = []
    for _, g in apilado.groupby("ticker", sort=False):
        g = g.copy()
        for c in settings.ml_technical_features:
            g[c] = rng.normal(size=len(g))
        g["target_ret_3m"] = np.log(g["close"].shift(-63)) - np.log(g["close"])
        partes.append(g)
    return pd.concat(partes)


# ------------------------------------------------------------------ calendario y moneda
def test_fechas_rebalanceo_ultimo_dia_habil_sin_ultimo_mes():
    fechas = pd.bdate_range("2024-01-01", "2024-04-10")
    r = est.fechas_rebalanceo(fechas)
    assert list(r) == [
        pd.Timestamp("2024-01-31"),
        pd.Timestamp("2024-02-29"),
        pd.Timestamp("2024-03-29"),
    ]


def test_convertir_a_mxn():
    r = est.convertir_a_mxn(np.array([0.10, 0.0]), np.array([20.0, 20.0]), np.array([22.0, 18.0]))
    np.testing.assert_allclose(r, [1.1 * 1.1 - 1, -0.1])


def test_rendimientos_mensuales_as_of_y_cetes_prorrateado():
    fechas = pd.DatetimeIndex(["2024-01-31", "2024-02-29", "2024-03-29"])
    close = pd.Series([100.0, 110.0, 99.0], index=fechas)
    # El FIX falta el 29 de febrero: se usa el último dato previo (28 de febrero).
    fix = pd.Series(
        [20.0, 21.0, 99.0, 21.0],
        index=pd.DatetimeIndex(["2024-01-31", "2024-02-28", "2024-03-01", "2024-03-29"]),
    )
    cetes = pd.Series([10.0, 9.0], index=pd.DatetimeIndex(["2024-01-25", "2024-02-29"]))
    r = est.rendimientos_mensuales(close, fix, cetes, fechas)
    assert len(r) == 2
    np.testing.assert_allclose(r["ret_usd"], [0.10, -0.10])
    np.testing.assert_allclose(r["fix_t"], [20.0, 21.0])
    np.testing.assert_allclose(r["ret_mxn"], [1.1 * 21 / 20 - 1, 0.9 * 21 / 21 - 1])
    # Tasa vigente en t (10 % el 31-ene, 9 % el 29-feb) prorrateada por días / 360.
    np.testing.assert_allclose(r["ret_cetes"], [0.10 * 29 / 360, 0.09 * 29 / 360])


# ------------------------------------------------------------------ costos y métricas
def test_simular_costos_por_operacion():
    idx = pd.date_range("2024-01-31", periods=5, freq="ME")
    invertido = pd.Series([True, True, False, True, True], index=idx)
    activo = pd.Series(0.02, index=idx)
    cetes = pd.Series(0.01, index=idx)
    sim = est.simular(invertido, activo, cetes, costo=0.001)
    assert sim["operacion"].tolist() == [True, False, True, True, False]
    esperado = [1.02 * 0.999 - 1, 0.02, 1.01 * 0.999 - 1, 1.02 * 0.999 - 1, 0.02]
    np.testing.assert_allclose(sim["ret"], esperado)
    # Sin costo, las operaciones se cuentan igual pero no restan.
    sin = est.simular(invertido, activo, cetes, costo=0.0)
    np.testing.assert_allclose(sin["ret"], [0.02, 0.02, 0.01, 0.02, 0.02])


def test_metricas_casos_conocidos():
    r = np.full(12, 0.01)
    assert est.rendimiento_anualizado(r) == pytest.approx(1.01**12 - 1)
    assert est.rendimiento_anualizado(np.full(24, 0.01)) == pytest.approx(1.01**12 - 1)
    assert est.volatilidad_anualizada(r) == pytest.approx(0.0)
    assert est.volatilidad_anualizada([0.01, -0.01]) == pytest.approx(
        np.std([0.01, -0.01], ddof=1) * np.sqrt(12)
    )
    # Exceso [0.01, 0.03]: media 0.02, desviación 0.01414 -> Sharpe = 0.02/0.01414*sqrt(12).
    assert est.sharpe([0.02, 0.04], [0.01, 0.01]) == pytest.approx(
        0.02 / np.std([0.01, 0.03], ddof=1) * np.sqrt(12)
    )
    assert np.isnan(est.sharpe([0.01, 0.01, 0.01], [0.01, 0.01, 0.01]))
    assert est.caida_maxima([100, 120, 90, 100, 130]) == pytest.approx(-0.25)
    assert est.caida_maxima([100, 110, 120]) == pytest.approx(0.0)


def test_metricas_serie_y_curva():
    idx = pd.date_range("2024-01-31", periods=4, freq="ME")
    sim = pd.DataFrame(
        {"ret": [0.1, -0.5, 0.0, 0.2], "invertido": [True] * 4, "operacion": [True, *[False] * 3]},
        index=idx,
    )
    m = est.metricas_serie(sim, pd.Series(0.0, index=idx))
    assert m["operaciones"] == 1
    assert m["pct_meses_invertido"] == 1.0
    assert m["rendimiento_acumulado"] == pytest.approx(1.1 * 0.5 * 1.2 - 1)
    assert m["caida_maxima"] == pytest.approx(-0.5)
    curva = est.curva_capital(sim["ret"], pd.Timestamp("2023-12-29"))
    assert curva.iloc[0] == 100.0 and len(curva) == 5
    assert curva.iloc[-1] == pytest.approx(100 * 1.1 * 0.5 * 1.2)


def test_evaluar_periodo_referencias():
    idx = pd.date_range("2024-01-31", periods=6, freq="ME")
    rend = pd.DataFrame(
        {
            "fecha_fin": idx + pd.offsets.MonthEnd(1),
            "ret_usd": [0.05, -0.1, 0.02, 0.03, -0.02, 0.04],
            "ret_cetes": 0.008,
        },
        index=idx,
    )
    rend["ret_mxn"] = rend["ret_usd"] * 1.1
    p10 = pd.Series([0.0, -0.2, 0.0, 0.0, 0.0, 0.0], index=idx)
    res = est.evaluar_periodo(p10, rend, umbral=-0.05, costo=0.001)
    m = res["metricas"]["MXN"]
    assert m["comprar_mantener"]["operaciones"] == 1
    assert m["cetes"]["operaciones"] == 0
    assert m["estrategia"]["operaciones"] == 3  # entra, sale el mes 2, vuelve a entrar
    assert m["estrategia"]["pct_meses_invertido"] == pytest.approx(5 / 6)
    curvas = res["curvas"]["USD"]
    assert curvas["estrategia"].iloc[0] == 100.0 and len(curvas) == 7
    assert m["cetes"]["rendimiento_acumulado"] == pytest.approx(1.008**6 - 1)


# ------------------------------------------------------------------ sin look-ahead
def test_predicciones_oos_sin_look_ahead(df_estrategia, settings):
    s = _settings(settings)
    cols = ["ret_12m", "vol_1m", "indice_ixic"]
    gspc = df_estrategia[df_estrategia["ticker"] == "^GSPC"].index
    decision = est.fechas_rebalanceo(gspc)
    decision = decision[decision >= pd.Timestamp("2002-01-01")]
    p = est.predicciones_oos(
        df_estrategia, cols, "target_ret_1m", 21, decision, ["^GSPC", "^IXIC"], s
    )
    assert not p.empty and set(p["ticker"]) == {"^GSPC", "^IXIC"}
    # El modelo de t solo usa filas cuyo target se realizó en o antes de t.
    assert (p["max_realizacion_train"] <= p["fecha_modelo"]).all()
    assert (p["fecha_modelo"] <= p["fecha"]).all()
    calendario = pd.DatetimeIndex(sorted(gspc.unique()))
    for corte, fin_train in p.groupby("fecha_modelo")["max_fecha_train"].first().items():
        assert calendario.get_loc(fin_train) == calendario.get_loc(corte) - 21

    # Alterar targets que se realizan después de un corte no cambia lo predicho hasta él.
    corte = sorted(p["fecha_modelo"].unique())[1]
    realiza = est.fecha_realizacion(df_estrategia, 21)
    alterado = df_estrategia.copy()
    clave = pd.MultiIndex.from_arrays([alterado.index, alterado["ticker"]])
    futuro = (realiza.reindex(clave) > corte).to_numpy()
    alterado.loc[futuro, "target_ret_1m"] = 5.0
    p2 = est.predicciones_oos(alterado, cols, "target_ret_1m", 21, decision, ["^GSPC", "^IXIC"], s)
    antes = p["fecha_modelo"] <= corte
    np.testing.assert_allclose(p.loc[antes, "p10_log"], p2.loc[antes, "p10_log"])
    assert not np.allclose(p.loc[~antes, "p10_log"], p2.loc[~antes, "p10_log"])


# ------------------------------------------------------------------ selección solo con validación
def _rend_sintetico() -> tuple[pd.DataFrame, dict[str, pd.Series]]:
    rng = np.random.default_rng(3)
    idx = pd.date_range("2005-01-31", periods=120, freq="ME")
    rend = pd.DataFrame(
        {
            "fecha_fin": idx + pd.offsets.MonthEnd(1),
            "ret_usd": rng.normal(0.008, 0.045, len(idx)),
            "ret_cetes": 0.004,
        },
        index=idx,
    )
    rend["ret_mxn"] = rend["ret_usd"] + rng.normal(0, 0.02, len(idx))
    rend["periodo"] = np.where(idx < pd.Timestamp("2013-01-01"), "validacion", "test")
    # La señal anticipa parcialmente el rendimiento en validación.
    p10 = {
        "1m": pd.Series(rend["ret_mxn"].to_numpy() * 0.5 - 0.04 + rng.normal(0, 0.02, 120), idx),
        "3m": pd.Series(rng.normal(-0.06, 0.03, 120), idx),
    }
    return rend, p10


def test_umbral_elegido_solo_con_validacion(settings):
    s = _settings(settings)
    rend, p10 = _rend_sintetico()
    rej = est.rejilla_validacion(p10, rend, s.estrategia_umbrales, s.estrategia_costo)
    rej_eleg, eleccion = est.elegir_configuracion(rej, s)
    assert set(rej["horizonte"]) == {"1m", "3m"}
    assert rej["n_meses"].max() == (rend["periodo"] == "validacion").sum()

    # Cambiar por completo el test (rendimientos y predicciones) no cambia nada.
    rend2 = rend.copy()
    en_test = rend2["periodo"] == "test"
    rend2.loc[en_test, ["ret_mxn", "ret_usd"]] = -0.3
    p10_2 = {h: s_.where(~en_test, 0.5) for h, s_ in p10.items()}
    rej2 = est.rejilla_validacion(p10_2, rend2, s.estrategia_umbrales, s.estrategia_costo)
    rej_eleg2, eleccion2 = est.elegir_configuracion(rej2, s)
    assert eleccion2 == eleccion
    pd.testing.assert_frame_equal(rej_eleg, rej_eleg2)


def test_penalizacion_por_operaciones(settings):
    rejilla = pd.DataFrame(
        {
            "horizonte": ["1m", "1m"],
            "umbral": [-0.05, 0.0],
            "sharpe": [0.5, 0.6],
            "operaciones_por_anio": [1.0, 10.0],
        }
    )
    s = _settings(settings, estrategia_suavizado=1)
    _, e = est.elegir_configuracion(rejilla, s)
    assert e["umbral"] == -0.05  # 0.6 - 0.1 * (10 - 4) < 0.5
    s0 = _settings(settings, estrategia_suavizado=1, estrategia_penalizacion_operacion=0.0)
    assert est.elegir_configuracion(rejilla, s0)[1]["umbral"] == 0.0


# ------------------------------------------------------------------ extremo a extremo
def _series(df: pd.DataFrame) -> dict[str, pd.Series]:
    out = {tk: g["close"] for tk, g in df.groupby("ticker")}
    fechas = df.index.unique().sort_values()
    out["fix"] = pd.Series(np.linspace(10, 20, len(fechas)), index=fechas)
    out["cetes"] = pd.Series(7.0, index=fechas[::5])
    return out


def test_ejecutar_y_cargar_resultados(df_estrategia, settings, monkeypatch):
    s = _settings(
        settings,
        estrategia_validacion_inicio="2001-12-31",
        estrategia_validacion_fin="2005-06-30",
        estrategia_test_inicio="2005-09-01",
        estrategia_test_fin="2007-06-30",
    )
    # Conjunto mínimo: las variables reales de B no existen en los datos sintéticos.
    monkeypatch.setattr(
        est, "columnas_corto", lambda df, c, st: ["ret_12m", "vol_1m", "rsi_14", "indice_ixic"]
    )
    with pytest.raises(FileNotFoundError, match="ml.estrategia"):
        est.cargar_resultados_estrategia(s)
    salida = est.ejecutar_estrategia(df_estrategia, _series(df_estrategia), s)
    assert (salida["version_dir"] / "predicciones_oos.parquet").exists()
    res = est.cargar_resultados_estrategia(s)
    assert res["activo_principal"] == "^GSPC"
    assert set(res["curvas"]["^GSPC"]) == {"validacion", "test"}
    curva = res["curvas"]["^GSPC"]["test"]["MXN"]
    assert curva[0]["estrategia"] == 100.0
    assert {"fecha", "estrategia", "comprar_mantener", "cetes", "invertido"} <= set(curva[0])
    m = res["metricas"]["^GSPC"]["test"]["MXN"]
    assert set(m) == {"estrategia", "comprar_mantener", "cetes"}
    assert res["eleccion"]["^GSPC"]["horizonte"] in {"1m", "3m"}
    assert res["eleccion"]["^GSPC"]["umbral"] in s.estrategia_umbrales
    assert "^GSPC" in res["conclusion"]
