"""Acciones individuales (MSFT, NVDA, WALMEX.MX): metadatos, limpieza y variables (sin red)."""

import numpy as np
import pandas as pd
import pytest

from core.config import Settings
from etl import pipeline
from etl.clean import clean_market
from etl.features import (
    add_cross_index_features,
    build_features,
    build_macro_disponible,
    columnas_explicativas,
    pares_cruzados,
)

ACCIONES = ["MSFT", "NVDA", "WALMEX.MX"]
INDICES_ETFS = ["^GSPC", "^IXIC", "SPY", "QQQ", "VOO"]
CRUZADAS = ["corr_63d", "beta_63d", "ret_rel_1m", "ret_rel_3m"]
CORTE = pd.Timestamp("2016-09-30")


def _precios(semilla: int, fechas: pd.DatetimeIndex) -> pd.DataFrame:
    """Caminata aleatoria con OHLC = close y volumen positivo."""
    rng = np.random.default_rng(semilla)
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.01, len(fechas))))
    return pd.DataFrame(
        {"open": close, "high": close, "low": close, "close": close, "volume": 1.0},
        index=pd.DatetimeIndex(fechas, name="fecha"),
    )


def _calendario_us() -> pd.DatetimeIndex:
    return pd.bdate_range("2015-01-01", periods=900)


def _calendario_bmv() -> pd.DatetimeIndex:
    """Calendario distinto al de EE. UU.: quita algunos días y agrega uno que EE. UU. no tiene."""
    base = pd.bdate_range("2015-01-01", periods=900)
    feriados_mx = base[[30, 200, 455, 610]]
    return base.difference(feriados_mx)


def _alterar_futuro(precios: pd.DataFrame, semilla: int) -> pd.DataFrame:
    out = precios.copy()
    futuro = out.index > CORTE
    rng = np.random.default_rng(semilla)
    factor = np.exp(rng.normal(0, 0.05, int(futuro.sum())))
    for c in ("open", "high", "low", "close"):
        out.loc[futuro, c] = out.loc[futuro, c].to_numpy() * factor
    return out


def _tablas(precios: dict[str, pd.DataFrame], macro_disp: pd.DataFrame, settings: Settings):
    tablas = {t: build_features(p, macro_disp, settings, ticker=t) for t, p in precios.items()}
    return add_cross_index_features(tablas, pares_cruzados(settings))


# ------------------------------------------------------------ metadatos
def test_metadatos_moneda_y_tipo(settings):
    assert settings.yf_acciones == ACCIONES
    assert settings.moneda_ticker("WALMEX.MX") == "MXN"
    assert settings.moneda_ticker("MSFT") == "USD"
    assert settings.moneda_ticker("NVDA") == "USD"
    assert settings.moneda_ticker("NO-EXISTE") == "USD"
    assert all(settings.tipo_ticker(t) == "accion" for t in ACCIONES)
    assert settings.tipo_ticker("^GSPC") == "indice"
    assert settings.tipo_ticker("SPY") == "etf"
    assert settings.tipo_ticker("^VIX") == "volatilidad"


def test_lista_de_indices_no_cambia(settings):
    # K-Means y el Inicio iteran `yf_tickers`: las acciones van en una lista aparte.
    assert settings.yf_tickers == INDICES_ETFS
    assert settings.etl_tickers_features == INDICES_ETFS + ACCIONES
    assert settings.etl_pares_cruzados == {"^GSPC": "^IXIC", "^IXIC": "^GSPC"}
    pares = pares_cruzados(settings)
    assert all(pares[t] == "^GSPC" for t in ACCIONES)
    assert pares["^GSPC"] == "^IXIC" and pares["^IXIC"] == "^GSPC"


# ------------------------------------------------------------ limpieza
def _crudo_con_feriados() -> pd.DataFrame:
    fechas = pd.bdate_range("2020-01-01", periods=10)
    close = np.linspace(10, 11, 10)
    volumen = np.full(10, 1000.0)
    volumen[[0, 5]] = 0.0  # feriados rellenados por el proveedor
    close[5] = close[4]
    return pd.DataFrame(
        {
            "fecha": fechas,
            "open": close,
            "high": close,
            "low": close,
            "close": close,
            "volume": volumen,
        }
    )


def test_clean_market_descarta_volumen_cero_en_acciones():
    crudo = _crudo_con_feriados()
    limpio, reporte = clean_market(crudo, descartar_volumen_cero=True)
    assert len(limpio) == 8
    assert (limpio["volume"] > 0).all()
    assert reporte["sin_operacion"] == 2
    assert reporte["fechas_sin_operacion"] == ["2020-01-01", "2020-01-08"]


def test_clean_market_por_defecto_no_cambia():
    crudo = _crudo_con_feriados()
    limpio, reporte = clean_market(crudo)
    assert len(limpio) == 10
    assert reporte["sin_operacion"] == 0


# ------------------------------------------------------------ variables
def test_acciones_sin_look_ahead(settings, macro):
    macro_disp = build_macro_disponible(macro, None, settings)
    us, bmv = _calendario_us(), _calendario_bmv()
    precios = {
        "^GSPC": _precios(1, us),
        "^IXIC": _precios(2, us),
        "MSFT": _precios(3, us),
        "WALMEX.MX": _precios(4, bmv),
    }
    base = _tablas(precios, macro_disp, settings)
    alterados = {t: _alterar_futuro(p, i) for i, (t, p) in enumerate(precios.items())}
    alt = _tablas(alterados, macro_disp, settings)
    for t in ("MSFT", "WALMEX.MX"):
        x = columnas_explicativas(base[t])
        pd.testing.assert_frame_equal(base[t].loc[:CORTE, x], alt[t].loc[:CORTE, x])
        # Mismas columnas que los índices (incluidas las cruzadas) y targets al final.
        assert list(base[t].columns) == list(base["^GSPC"].columns)
        assert base[t].columns[-1].startswith("target_")
        for etiqueta, h in (("1m", 21), ("3m", 63), ("6m", 126), ("12m", 252)):
            col = f"target_ret_{etiqueta}"
            assert base[t][col].iloc[-h:].isna().all()
            log_c = np.log(precios[t]["close"])
            esperado = log_c.shift(-h) - log_c
            assert np.allclose(base[t][col].dropna(), esperado.dropna())


def test_macro_alineada_al_calendario_bmv(settings, macro):
    macro_disp = build_macro_disponible(macro, None, settings)
    bmv = _calendario_bmv()
    tabla = build_features(_precios(4, bmv), macro_disp, settings, ticker="WALMEX.MX")
    assert tabla.index.equals(bmv)
    for t in bmv[[100, 400, 800]]:
        ultimo = macro_disp.loc[:t].iloc[-1]
        assert tabla.loc[t, "cetes28"] == pytest.approx(ultimo["cetes28"])
        assert tabla.loc[t, "inflacion_anual"] == pytest.approx(ultimo["inflacion_anual"])


def test_cruzadas_de_acciones_contra_gspc(settings):
    us, bmv = _calendario_us(), _calendario_bmv()
    precios = {"^GSPC": _precios(1, us), "^IXIC": _precios(2, us), "WALMEX.MX": _precios(4, bmv)}
    tablas = _tablas(precios, pd.DataFrame(), settings)
    w = tablas["WALMEX.MX"]
    assert w[CRUZADAS].notna().any().all()
    # Solo fechas comunes con ^GSPC (sin rellenar): la beta coincide con el cálculo manual.
    comunes = bmv.intersection(us)
    lw = np.log(precios["WALMEX.MX"].loc[comunes, "close"])
    lg = np.log(precios["^GSPC"].loc[comunes, "close"])
    rw, rg = lw.diff(), lg.diff()
    t = comunes[500]
    i = comunes.get_loc(t)
    ventana = slice(i - 62, i + 1)
    beta = rw.iloc[ventana].cov(rg.iloc[ventana]) / rg.iloc[ventana].var()
    assert w.loc[t, "beta_63d"] == pytest.approx(beta)
    assert w.loc[t, "ret_rel_1m"] == pytest.approx(
        (lw.iloc[i] - lw.iloc[i - 21]) - (lg.iloc[i] - lg.iloc[i - 21])
    )
    # Fechas de la BMV sin cotización de ^GSPC no se rellenan.
    solo_bmv = bmv.difference(us)
    assert w.loc[solo_bmv, CRUZADAS].isna().all().all()


def test_indices_no_cambian_al_agregar_acciones(settings, macro):
    macro_disp = build_macro_disponible(macro, None, settings)
    us = _calendario_us()
    indices = {"^GSPC": _precios(1, us), "^IXIC": _precios(2, us), "SPY": _precios(5, us)}
    solo = add_cross_index_features(
        {t: build_features(p, macro_disp, settings, ticker=t) for t, p in indices.items()},
        settings.etl_pares_cruzados,
    )
    con_acciones = _tablas(
        {**indices, "MSFT": _precios(3, us), "WALMEX.MX": _precios(4, _calendario_bmv())},
        macro_disp,
        settings,
    )
    for t in indices:
        pd.testing.assert_frame_equal(solo[t], con_acciones[t])
    # Los ETFs siguen sin columnas cruzadas.
    assert not set(CRUZADAS) & set(con_acciones["SPY"].columns)


# ------------------------------------------------------------ pipeline (sin red)
def test_pipeline_con_acciones_sin_red(settings, monkeypatch):
    us, bmv = _calendario_us(), _calendario_bmv()
    semillas = {t: i for i, t in enumerate([*INDICES_ETFS, *ACCIONES, "^VIX"])}

    def falso_yf(ticker: str, _settings: Settings) -> pd.DataFrame:
        precios = _precios(semillas[ticker], bmv if ticker == "WALMEX.MX" else us)
        if ticker == "WALMEX.MX":
            precios.loc[precios.index[50], "volume"] = 0.0  # día sin operación
        crudo = precios.reset_index()
        crudo.insert(0, "ticker", ticker)
        return crudo

    monkeypatch.setattr(pipeline, "extract_yfinance", falso_yf)
    resultado = pipeline.run_pipeline(settings)  # Banxico/FRED fallan sin token: se registra

    series = resultado["series"].set_index("serie")
    assert series.loc["WALMEX.MX", "sin_operacion"] == 1
    assert series.loc["MSFT", "estado"] == "ok"
    macro = resultado["series"][resultado["series"]["fuente"].isin(["banxico", "fred"])]
    assert (macro["estado"] == "error").all()

    feats = resultado["features"].set_index("ticker")
    assert list(feats.index) == INDICES_ETFS + ACCIONES
    assert feats.loc["WALMEX.MX", "moneda"] == "MXN"
    assert feats.loc["NVDA", "moneda"] == "USD"
    assert feats.loc["MSFT", "tipo"] == "accion"
    assert feats.loc["^GSPC", "tipo"] == "indice"
    assert feats.loc["WALMEX.MX", "filas"] == len(bmv) - 1

    todo = pd.read_parquet(f"{settings.data_dir}/processed/features_all.parquet")
    assert set(todo["ticker"]) == set(INDICES_ETFS + ACCIONES)
    w = pd.read_parquet(f"{settings.data_dir}/processed/features/WALMEXMX.parquet")
    assert set(CRUZADAS) <= set(w.columns)
