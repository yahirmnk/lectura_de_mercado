"""Pruebas de variables: ausencia de look-ahead, rezagos de publicación y targets."""

import numpy as np
import pandas as pd
import pytest

from etl.features import (
    align_asof,
    build_features,
    build_macro_disponible,
    build_targets,
    columnas_explicativas,
)

CORTE = pd.Timestamp("2017-06-30")


def _tabla(precios, macro, settings) -> pd.DataFrame:
    vix = precios["close"] / 5
    disp = build_macro_disponible(macro, vix, settings)
    return build_features(precios, disp, settings, ticker="X")


def test_cambiar_futuro_no_altera_variables_pasadas(precios, macro, settings) -> None:
    base = _tabla(precios, macro, settings)

    precios_alt = precios.copy()
    precios_alt.loc[precios_alt.index > CORTE, ["open", "high", "low", "close"]] *= 3.0
    macro_alt = {}
    for k, s in macro.items():
        s = s.copy()
        s.loc[s.index > CORTE] = s.loc[s.index > CORTE] * 10 + 1
        macro_alt[k] = s
    alterada = _tabla(precios_alt, macro_alt, settings)

    x = columnas_explicativas(base)
    pd.testing.assert_frame_equal(base.loc[:CORTE, x], alterada.loc[:CORTE, x])
    # Los targets sí miran al futuro: deben cambiar cerca del corte.
    assert not base.loc[:CORTE, "target_ret_12m"].equals(alterada.loc[:CORTE, "target_ret_12m"])


def test_inpc_respeta_rezago_de_publicacion(macro, settings) -> None:
    disp = build_macro_disponible({"inpc": macro["inpc"]}, None, settings)
    calendario = pd.DatetimeIndex(["2017-06-14", "2017-06-15", "2017-06-30"])
    alineado = align_asof(calendario, disp)
    inpc = macro["inpc"]
    # INPC de mayo (fin de mes 31/05 + 15 días) se conoce desde el 15 de junio.
    assert alineado.loc["2017-06-14", "inpc"] == pytest.approx(inpc.loc["2017-04-01"])
    assert alineado.loc["2017-06-15", "inpc"] == pytest.approx(inpc.loc["2017-05-01"])
    esperado = inpc.loc["2017-05-01"] / inpc.loc["2016-05-01"] - 1
    assert alineado.loc["2017-06-30", "inflacion_anual"] == pytest.approx(esperado)


def test_serie_diaria_con_rezago_de_un_dia_habil(macro, settings) -> None:
    disp = build_macro_disponible({"us10y": macro["us10y"]}, None, settings)
    alineado = align_asof(pd.DatetimeIndex(["2017-06-02"]), disp)  # viernes
    assert alineado.loc["2017-06-02", "us10y"] == pytest.approx(macro["us10y"].loc["2017-06-01"])


def test_semanal_se_rellena_solo_hacia_adelante(macro, settings) -> None:
    disp = build_macro_disponible({"cetes28": macro["cetes28"]}, None, settings)
    cetes = macro["cetes28"]
    alineado = align_asof(pd.DatetimeIndex(["2014-01-06", "2017-06-09"]), disp)
    assert np.isnan(alineado.loc["2014-01-06", "cetes28"])  # antes de la primera subasta
    ultimo = cetes.loc[:"2017-06-09"].iloc[-1]
    assert alineado.loc["2017-06-09", "cetes28"] == pytest.approx(ultimo)


def test_targets_son_rendimientos_futuros() -> None:
    close = pd.Series(np.exp(np.arange(30, dtype=float) * 0.01))
    t = build_targets(close, [21])
    assert list(t.columns) == ["target_ret_1m"]
    assert t["target_ret_1m"].iloc[0] == pytest.approx(np.log(close.iloc[21] / close.iloc[0]))
    assert t["target_ret_1m"].iloc[-21:].isna().all()
    assert t["target_ret_1m"].iloc[:-21].notna().all()


def test_tabla_separa_targets_y_calcula_spreads(precios, macro, settings) -> None:
    tabla = _tabla(precios, macro, settings)
    targets = [c for c in tabla.columns if c.startswith("target_")]
    assert targets == ["target_ret_1m", "target_ret_3m", "target_ret_6m", "target_ret_12m"]
    assert not set(targets) & set(columnas_explicativas(tabla))
    fila = tabla.loc[CORTE]
    assert fila["tasa_real_mx"] == pytest.approx(fila["cetes28"] - 100 * fila["inflacion_anual"])
    assert fila["pendiente_us"] == pytest.approx(fila["us10y"] - fila["fed_funds"])
    assert fila["ret_1m"] == pytest.approx(
        np.log(precios["close"].loc[CORTE] / precios["close"].shift(21).loc[CORTE])
    )
