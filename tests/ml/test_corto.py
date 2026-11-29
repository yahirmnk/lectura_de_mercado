"""Horizontes cortos (1 y 3 meses): partición, folds, baseline, entrenamiento y simulación."""

import numpy as np
import pandas as pd
import pytest

from etl.features import add_cross_index_features, build_features
from ml.baseline import BaselineHistorico, cuantiles_historicos
from ml.data import (
    PREFIJO_INTERACCION,
    columnas_conjunto,
    columnas_corto,
    folds_por_fecha,
    preparar_dataset,
    separar_train_test_periodo,
    ultima_fila_features,
)
from ml.montecarlo import (
    HORIZONTES,
    ContextoCorto,
    ContextoMC,
    HorizonteNoDisponibleError,
    cargar_contexto,
    cargar_contextos_cortos,
    horizontes_disponibles,
    simular,
    simular_horizonte_corto,
)
from ml.registry import directorio_version, guardar_artefactos, guardar_metadata
from ml.train_corto import (
    _imprimir,
    diferencia_medianas,
    ejecutar_corto,
    ejecutar_produccion_corto,
    particion_horizonte,
)
from ml.train_produccion import entrenar_produccion

Q1M = {"q10": -0.05, "q50": 0.01, "q90": 0.045}
Q3M = {"q10": -0.09, "q50": 0.02, "q90": 0.09}


# ------------------------------------------------------------ fixtures
@pytest.fixture
def largo(settings) -> pd.DataFrame:
    """Formato largo sintético construido con el ETL real (dos índices + cruzadas)."""
    rng = np.random.default_rng(11)
    fechas = pd.bdate_range("2000-01-03", periods=1700)
    comun = rng.normal(0.0003, 0.009, len(fechas))
    tablas = {}
    for ticker, extra in (("^GSPC", 0.004), ("^IXIC", 0.007)):
        close = 100 * np.exp(np.cumsum(comun + rng.normal(0, extra, len(fechas))))
        precios = pd.DataFrame({"close": close}, index=pd.DatetimeIndex(fechas, name="fecha"))
        tablas[ticker] = build_features(precios, pd.DataFrame(), settings, ticker=ticker)
    tablas = add_cross_index_features(tablas, settings.etl_pares_cruzados)
    df = pd.concat(tablas.values())
    df["cetes28"] = np.tile(np.linspace(9, 4, len(fechas)), 2)
    return df


@pytest.fixture
def ajustes(settings):
    """Configuración pequeña para entrenar en segundos."""
    return settings.model_copy(
        update={
            "ml_cv_splits": 2,
            "ml_cv_test_size": 120,
            "ml_corto_test_inicio": "2005-06-01",
            "ml_corto_test_fin": "2006-01-31",
            "ml_corto_n_trials": 1,
            "ml_shap_sample": 200,
            "ml_baseline_min_obs": 50,
            "ml_corto_conjuntos": {
                "M": {"base": "B", "extras": []},
                "TI": {"base": "B", "extras": ["tecnicas", "interacciones"]},
            },
            "model_version_corto": "corto-t",
            "model_version_corto_produccion": "corto-t-prod",
            "model_version_produccion": "vlargo",
        }
    )


@pytest.fixture
def contexto() -> ContextoMC:
    cortos = {
        "corto_1m": ContextoCorto(
            "corto_1m",
            21,
            1,
            {"^GSPC": Q1M, "^IXIC": {"q10": -0.08, "q50": 0.012, "q90": 0.07}},
            {"^GSPC": Q1M, "^IXIC": Q1M},
            {"^GSPC": "2026-11-27", "^IXIC": "2026-11-27"},
            version="corto-x",
        ),
        "corto_3m": ContextoCorto(
            "corto_3m",
            63,
            3,
            {"^GSPC": Q3M, "^IXIC": {"q10": -0.14, "q50": 0.025, "q90": 0.13}},
            {"^GSPC": Q3M, "^IXIC": Q3M},
            version="corto-x",
        ),
    }
    return ContextoMC(
        cuantiles_modelo={
            "^GSPC": {"q10": -0.15, "q50": 0.08, "q90": 0.25},
            "^IXIC": {"q10": -0.25, "q50": 0.1, "q90": 0.35},
        },
        cuantiles_base={"^GSPC": {"q10": -0.18, "q50": 0.09, "q90": 0.28}}
        | {"^IXIC": {"q10": -0.18, "q50": 0.09, "q90": 0.28}},
        tasa_cetes=7.0,
        inflacion_anual=0.04,
        version="vX",
        cortos=cortos,
    )


# ------------------------------------------------------------ partición y folds
@pytest.mark.parametrize("h", [21, 63])
def test_periodo_fijo_con_purga_igual_al_horizonte(h):
    fechas = pd.bdate_range("2000-01-03", periods=2500)
    apiladas = fechas.append(fechas)
    train, test = separar_train_test_periodo(apiladas, "2007-01-02", "2008-12-31", h)
    unicas = pd.DatetimeIndex(sorted(set(fechas)))
    pos_fin, pos_ini = unicas.get_loc(train.max()), unicas.get_loc(test.min())
    assert pos_ini - pos_fin - 1 == h
    assert unicas[pos_fin + h] < test.min()  # el target de la última fecha de train ya se realizó
    assert test.min() >= pd.Timestamp("2007-01-02")
    assert test.max() <= pd.Timestamp("2008-12-31")
    assert not set(train) & set(test)
    # Nada posterior al test se usa.
    assert train.max() < test.min()


@pytest.mark.parametrize("h", [21, 63])
def test_folds_por_fecha_con_gap_horizonte(h):
    fechas = pd.bdate_range("2000-01-03", periods=2000)
    filas = pd.DatetimeIndex(np.sort(np.concatenate([fechas.values, fechas.values])))
    folds = folds_por_fecha(filas, n_splits=3, gap=h, test_size=200)
    unicas = pd.DatetimeIndex(sorted(set(fechas)))
    for idx_tr, idx_va in folds:
        f_tr, f_va = filas[idx_tr], filas[idx_va]
        assert unicas.get_loc(f_va.min()) - unicas.get_loc(f_tr.max()) - 1 == h
        assert len(idx_va) == 2 * f_va.nunique()  # las dos filas de cada fecha juntas
        assert not set(f_tr) & set(f_va)


def test_particion_horizonte_usa_test_fijo(largo, ajustes):
    tr, te = particion_horizonte(largo, 63, "target_ret_3m", ajustes)
    assert te.min() >= pd.Timestamp(ajustes.ml_corto_test_inicio)
    assert te.max() <= pd.Timestamp(ajustes.ml_corto_test_fin)
    unicas = pd.DatetimeIndex(sorted(set(largo.index)))
    assert unicas.get_loc(te.min()) - unicas.get_loc(tr.max()) - 1 == 63


# ------------------------------------------------------------ baseline
@pytest.mark.parametrize("h", [21, 63])
def test_baseline_corto_sin_look_ahead(h):
    rng = np.random.default_rng(2)
    fechas = pd.bdate_range("2001-01-01", periods=900)
    y = pd.Series(rng.normal(0.01, 0.05, 900), index=fechas)
    y.iloc[-h:] = np.nan
    i = 600
    base = cuantiles_historicos(y, [0.1, 0.5, 0.9], h, None, 50).iloc[i]
    esperado = np.quantile(y.iloc[: i - h + 1], 0.5)
    assert base["q50"] == pytest.approx(esperado)
    alterada = y.copy()
    alterada.iloc[i - h + 1 :] = 5.0  # targets aún no realizados en t = i
    nueva = cuantiles_historicos(alterada, [0.1, 0.5, 0.9], h, None, 50).iloc[i]
    pd.testing.assert_series_equal(base, nueva)


def test_baseline_corto_por_indice(largo):
    b = BaselineHistorico([0.1, 0.5, 0.9], 21, None, 50).fit(largo, "target_ret_1m")
    assert set(b.series) == {"^GSPC", "^IXIC"}
    assert b.horizonte == 21
    actual = b.cuantiles_actuales("^IXIC")
    assert actual["q10"] < actual["q50"] < actual["q90"]


# ------------------------------------------------------------ conjuntos de variables
def test_columnas_corto_y_12m_sin_tecnicas(largo, ajustes):
    b = columnas_conjunto(largo, "B", ajustes)
    assert not set(ajustes.ml_technical_features) & set(b)  # el 12 m no cambia
    m = columnas_corto(largo, "M", ajustes)
    ti = columnas_corto(largo, "TI", ajustes)
    assert m == b
    assert set(ajustes.ml_technical_features) <= set(ti)
    inter = [c for c in ti if c.startswith(PREFIJO_INTERACCION)]
    assert inter and all(c[len(PREFIJO_INTERACCION) :] in largo.columns for c in inter)
    datos = preparar_dataset(largo, ti, ajustes, target="target_ret_1m")
    gspc = datos[datos["ticker"] == "^GSPC"]
    ixic = datos[datos["ticker"] == "^IXIC"]
    assert (gspc[inter] == 0).all().all()
    assert np.allclose(ixic["ixic_x_ret_1m"], ixic["ret_1m"])
    _, fila = ultima_fila_features(largo, "^IXIC", ti)
    assert list(fila.columns) == ti
    with pytest.raises(ValueError):
        columnas_corto(largo, "ZZ", ajustes)


def test_diferencia_medianas():
    filas = pd.DataFrame(
        {
            "fecha": pd.to_datetime(["2020-01-01"] * 2 + ["2020-01-02"] * 2),
            "ticker": ["^GSPC", "^IXIC"] * 2,
        }
    )
    d = diferencia_medianas(filas, np.array([0.01, 0.03, 0.02, 0.02]))
    assert d["n_fechas"] == 2
    assert d["media_abs"] == pytest.approx(0.01)
    assert d["fraccion_distintas"] == pytest.approx(0.5)


# ------------------------------------------------------------ entrenamiento de punta a punta
def test_entrenamiento_corto_evaluado_y_produccion(largo, ajustes, capsys):
    salida = ejecutar_corto(largo, ajustes)
    _imprimir(salida["resultados"], salida["actuales"], ajustes.ml_quantiles)
    assert "Test (única evaluación)" in capsys.readouterr().out
    meta = salida["metadata"]
    assert meta["version"] == "corto-t" and "ADR-008" in meta["nota_adr008"]
    for etq, dias in ajustes.ml_corto_horizontes.items():
        h = meta["horizontes"][etq]
        assert h["dias"] == dias and h["validacion"]["gap"] == dias
        assert h["periodos"]["purga_fechas"] == dias
        assert h["conjunto_elegido"] in ajustes.ml_corto_conjuntos
        assert set(h["metricas_test"]["modelo"]) == {"global", "^GSPC", "^IXIC"}
        assert set(h["comparacion_conjuntos"]) == set(ajustes.ml_corto_conjuntos)
        # Elección por validación (no por test).
        val = {
            c: r["validacion_modelo"]["global"]["pinball_media"]
            for c, r in h["comparacion_conjuntos"].items()
        }
        assert h["conjunto_elegido"] == min(val, key=val.get)
        assert "test_modelo" not in h["comparacion_conjuntos"][h["conjunto_elegido"]]
        assert h["periodos"]["train"]["fin"] < h["periodos"]["test"]["inicio"]
    carpeta = directorio_version(ajustes, "corto-t")
    assert (carpeta / "h1m_p10.joblib").exists() and (carpeta / "baseline_h3m.joblib").exists()

    prod = ejecutar_produccion_corto(largo, ajustes)
    mp = prod["metadata"]
    assert mp["tipo"] == "produccion" and mp["metricas_reportadas"]["fuente"] == "corto-t"
    for etq in ajustes.ml_corto_horizontes:
        assert mp["horizontes"][etq]["variables"] == meta["horizontes"][etq]["variables"]
        assert (
            mp["horizontes"][etq]["mejores_hiperparametros"]
            == meta["horizontes"][etq]["mejores_hiperparametros"]
        )
        # Producción usa más fechas que el train evaluado.
        assert (
            mp["horizontes"][etq]["periodo_entrenamiento"]["fin"]
            > meta["horizontes"][etq]["periodos"]["test"]["fin"]
        )
    assert set(prod["ejemplos"]) == {"corto_1m", "corto_3m"}

    cortos = cargar_contextos_cortos(ajustes, largo)
    assert set(cortos) == {"corto_1m", "corto_3m"}
    assert cortos["corto_3m"].version == "corto-t-prod"


def test_cargar_contexto_con_y_sin_cortos(largo, ajustes):
    # Versión larga mínima (como v2) para que cargar_contexto funcione.
    from pathlib import Path

    variables = ["ret_12m", "vol_1m", "cetes28", "indice_ixic"]
    params = {
        q: {"n_estimators": 10, "num_leaves": 3, "min_child_samples": 50}
        for q in ("q10", "q50", "q90")
    }
    res = entrenar_produccion(
        largo, {"variables": variables, "mejores_hiperparametros": params}, ajustes
    )
    carpeta = directorio_version(ajustes, "vlargo")
    guardar_artefactos(
        carpeta,
        {
            **{f"p{round(a * 100)}": m for a, m in res["modelos"].items()},
            "baseline": res["baseline"],
        },
    )
    guardar_metadata(carpeta, {"version": "vlargo", "variables": variables})
    procesado = Path(ajustes.data_dir) / "processed"
    procesado.mkdir(parents=True, exist_ok=True)
    largo.to_parquet(procesado / "features_all.parquet")

    sin = cargar_contexto(ajustes)
    assert sin.cortos == {} and sin.error_corto
    assert horizontes_disponibles(sin) == ["largo_12m"]
    assert simular(10_000, 2, "SPY", n_sims=300, settings=ajustes, contexto=sin)["p50"] > 0
    with pytest.raises(HorizonteNoDisponibleError, match="corto_1m"):
        simular(10_000, 1, "SPY", horizonte="corto_1m", settings=ajustes, contexto=sin)

    ejecutar_corto(largo, ajustes)
    ejecutar_produccion_corto(largo, ajustes)
    con = cargar_contexto(ajustes)
    assert con.error_corto is None
    assert horizontes_disponibles(con) == ["largo_12m", "corto_3m", "corto_1m"]
    r = simular(10_000, 7, "QQQ", horizonte="corto_3m", n_sims=500, settings=ajustes, contexto=con)
    assert r["version_modelo"] == "corto-t-prod" and r["indice"] == "^IXIC"


# ------------------------------------------------------------ simulación corta
@pytest.mark.parametrize("meses", [1, 3])
def test_simular_horizonte_corto_monotono(meses):
    q = Q1M if meses == 1 else Q3M
    r = simular_horizonte_corto(10_000, meses, q, 20_000, 3)
    assert r["p10"] <= r["p50"] <= r["p90"]
    assert 0.0 <= r["prob_perdida"] <= 1.0
    t = r["trayectorias"]["t"]
    assert t[0] == 0.0 and t[-1] == pytest.approx(meses / 12)
    assert len(t) == 4 * meses + 1
    assert r["trayectorias"]["p50"][0] == pytest.approx(10_000)
    # El valor final reproduce los cuantiles (split-normal en log).
    assert np.log(r["p50"] / 10_000) == pytest.approx(q["q50"], abs=0.003)
    assert np.log(r["p10"] / 10_000) == pytest.approx(q["q10"], abs=0.004)
    assert np.log(r["p90"] / 10_000) == pytest.approx(q["q90"], abs=0.004)
    assert r["rendimiento_anualizado_p50"] == pytest.approx((r["p50"] / 10_000) ** (12 / meses) - 1)


@pytest.mark.parametrize("horizonte", ["corto_1m", "corto_3m"])
def test_simular_corto_esquema(contexto, settings, horizonte):
    largo = simular(10_000, 3, "SPY", n_sims=500, settings=settings, contexto=contexto)
    r = simular(
        10_000,
        99,
        "SPY",
        horizonte=horizonte,
        n_sims=2000,
        semilla=1,
        settings=settings,
        contexto=contexto,
    )
    meses = HORIZONTES[horizonte]
    assert r["horizonte"] == horizonte and r["plazo_meses"] == meses
    assert r["plazo_anios"] == pytest.approx(meses / 12)  # plazo_anios se ignora
    assert set(largo) - {"cuantiles_anio1_simple", "cuantiles_siguientes_simple"} <= set(r)
    assert {"cuantiles_horizonte_simple", "cuantiles_base_simple"} <= set(r)
    assert r["indice"] == "^GSPC" and r["version_modelo"] == "corto-x"
    assert r["p10"] <= r["p50"] <= r["p90"] and 0 <= r["prob_perdida"] <= 1
    assert isinstance(r["supuestos"], str) and "USD" in r["nota_moneda"]
    qqq = simular(
        10_000,
        1,
        "QQQ",
        horizonte=horizonte,
        n_sims=2000,
        semilla=1,
        settings=settings,
        contexto=contexto,
    )
    assert qqq["indice"] == "^IXIC" and qqq["p90"] - qqq["p10"] > r["p90"] - r["p10"]
    # Misma semilla -> mismo resultado.
    assert r == simular(
        10_000,
        1,
        "SPY",
        horizonte=horizonte,
        n_sims=2000,
        semilla=1,
        settings=settings,
        contexto=contexto,
    )


@pytest.mark.parametrize("horizonte", ["corto_1m", "corto_3m"])
def test_cetes_corto(contexto, settings, horizonte):
    meses = HORIZONTES[horizonte]
    r = simular(10_000, 5, "CETES28", horizonte=horizonte, settings=settings, contexto=contexto)
    esperado = 10_000 * (1 + 0.07 * 28 / 360) ** (365 * meses / 12 / 28)
    assert r["p50"] == pytest.approx(esperado)
    assert r["prob_perdida"] == 0.0 and r["indice"] is None
    assert r["horizonte"] == horizonte and r["plazo_meses"] == meses
    assert "MXN" in r["nota_moneda"]
    # CETES no necesita modelos cortos.
    sin = ContextoMC(contexto.cuantiles_modelo, contexto.cuantiles_base, 7.0, 0.04)
    r2 = simular(10_000, 5, "CETES28", horizonte=horizonte, settings=settings, contexto=sin)
    assert r2["p50"] == pytest.approx(esperado) and r2["version_modelo"] is None


def test_horizontes_y_errores(contexto, settings):
    assert horizontes_disponibles(contexto) == ["largo_12m", "corto_3m", "corto_1m"]
    with pytest.raises(ValueError, match="Horizonte desconocido"):
        simular(10_000, 1, "SPY", horizonte="corto_6m", settings=settings, contexto=contexto)
    sin = ContextoMC(contexto.cuantiles_modelo, contexto.cuantiles_base, 7.0, 0.04)
    with pytest.raises(HorizonteNoDisponibleError):
        simular(10_000, 1, "SPY", horizonte="corto_3m", settings=settings, contexto=sin)
    with pytest.raises(ValueError):
        simular(10_000, 1, "XYZ", horizonte="corto_1m", settings=settings, contexto=contexto)
    with pytest.raises(ValueError):
        simular(-5, 1, "SPY", horizonte="corto_1m", settings=settings, contexto=contexto)


# ------------------------------------------------------------ largo 12 m sin cambios
# Valores obtenidos con ml/montecarlo.py ANTES de agregar horizontes (commit 838919b).
REFERENCIA_LARGO = {
    ("SPY", 3): (
        8095.300939762662,
        12143.038874235022,
        17470.179097140557,
        12591.568672405847,
        0.265,
    ),
    ("QQQ", 4.5): (
        7764.999158657467,
        13476.447223145966,
        22261.55943723922,
        14452.804411614872,
        0.243,
    ),
    ("CETES28", 2): (11520.689776643958,) * 4 + (0.0,),
}


@pytest.mark.parametrize(("inst", "plazo"), list(REFERENCIA_LARGO))
def test_largo_12m_identico_al_anterior(settings, inst, plazo):
    ctx = ContextoMC(
        cuantiles_modelo={
            "^GSPC": {"q10": -0.15, "q50": 0.08, "q90": 0.25},
            "^IXIC": {"q10": -0.25, "q50": 0.1, "q90": 0.35},
        },
        cuantiles_base={
            "^GSPC": {"q10": -0.18, "q50": 0.09, "q90": 0.28},
            "^IXIC": {"q10": -0.18, "q50": 0.09, "q90": 0.28},
        },
        tasa_cetes=7.0,
        inflacion_anual=0.04,
    )
    por_defecto = simular(
        10_000, plazo, inst, n_sims=4000, semilla=7, settings=settings, contexto=ctx
    )
    explicito = simular(
        10_000,
        plazo,
        inst,
        n_sims=4000,
        semilla=7,
        settings=settings,
        contexto=ctx,
        horizonte="largo_12m",
    )
    assert por_defecto == explicito
    assert "horizonte" not in por_defecto and "plazo_meses" not in por_defecto
    p10, p50, p90, media, prob = REFERENCIA_LARGO[(inst, plazo)]
    assert por_defecto["p10"] == p10 and por_defecto["p50"] == p50 and por_defecto["p90"] == p90
    assert por_defecto["media"] == media and por_defecto["prob_perdida"] == prob
