"""Acciones individuales: purga, baseline, alternativas, entrenamiento, K-Means y Monte Carlo."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from ml.acciones import (
    COLUMNA_FIN_TARGET,
    agregar_indicadores_acciones,
    baseline_acciones,
    cargar_contexto_acciones,
    cargar_kmeans_acciones,
    columnas_acciones,
    folds_purgados,
    indicador_accion,
    preparar_dataset_acciones,
    separar_train_test_acciones,
)
from ml.baseline import cuantiles_historicos
from ml.clustering import VARIABLES, construir_observaciones
from ml.data import COLUMNA_INDICADOR
from ml.montecarlo import (
    NOTA_SESGO_ACCION,
    ContextoAcciones,
    ContextoMC,
    HorizonteNoDisponibleError,
    InstrumentoNoDisponibleError,
    cargar_contexto,
    instrumentos_disponibles,
    simular,
)
from ml.registry import cargar_metadata, directorio_version, guardar_artefactos, guardar_metadata
from ml.train_acciones import (
    _imprimir_test,
    _imprimir_validacion,
    ejecutar_acciones,
    ejecutar_produccion_acciones,
    elegir_alternativas,
    entrenar_kmeans_acciones,
)
from ml.train_produccion import entrenar_produccion

ACCIONES = ["MSFT", "NVDA", "WALMEX.MX"]
Q_ACC = {
    "MSFT": {"q10": -0.2, "q50": 0.12, "q90": 0.4},
    "NVDA": {"q10": -0.4, "q50": 0.25, "q90": 0.9},
    "WALMEX.MX": {"q10": -0.15, "q50": 0.08, "q90": 0.3},
}


# ------------------------------------------------------------ datos sintéticos
def _tabla(ticker: str, fechas: pd.DatetimeIndex, rng: np.random.Generator, sd: float):
    """Tabla de variables y target a 12 m de un instrumento en SU calendario."""
    close = pd.Series(100 * np.exp(np.cumsum(rng.normal(0.0004, sd, len(fechas)))), index=fechas)
    df = pd.DataFrame(index=pd.DatetimeIndex(fechas, name="fecha"))
    df["ticker"] = ticker
    df["close"] = close
    df["ret_12m"] = np.log(close) - np.log(close.shift(252))
    df["vol_1m"] = np.log(close).diff().rolling(21).std() * np.sqrt(252)
    df["cetes28"] = np.linspace(9, 5, len(fechas))
    df["tasa_objetivo"] = np.linspace(9, 5, len(fechas))
    df["spread_cetes_objetivo"] = 0.1
    df["inpc"] = np.linspace(80, 120, len(fechas))
    df["tipo_cambio_fix"] = np.linspace(10, 20, len(fechas))
    df["outlier_ret_1d"] = False
    df["rsi_14"] = 50 + 10 * np.tanh(np.log(close).diff(14).fillna(0) * 10)
    df["target_ret_12m"] = np.log(close.shift(-252)) - np.log(close)
    return df


@pytest.fixture
def largo() -> pd.DataFrame:
    """Índices y acciones; WALMEX.MX con calendario propio (otros feriados) y desde después."""
    rng = np.random.default_rng(3)
    fechas = pd.bdate_range("2000-01-03", periods=2000)
    walmex = fechas[150:][np.arange(len(fechas) - 150) % 37 != 5]
    partes = [
        _tabla("^GSPC", fechas, rng, 0.01),
        _tabla("^IXIC", fechas, rng, 0.013),
        _tabla("MSFT", fechas, rng, 0.016),
        _tabla("NVDA", fechas, rng, 0.03),
        _tabla("WALMEX.MX", walmex, rng, 0.014),
    ]
    return pd.concat(partes)


@pytest.fixture
def ajustes(settings):
    """Configuración pequeña para entrenar en segundos."""
    return settings.model_copy(
        update={
            "ml_cv_splits": 2,
            "ml_cv_test_size": 120,
            "ml_acciones_test_inicio": "2005-06-01",
            "ml_acciones_test_fin": "2006-01-31",
            "ml_acciones_n_trials": 1,
            "ml_shap_sample": 200,
            "ml_baseline_min_obs": 50,
            "model_version_acciones": "acc-t",
            "model_version_acciones_produccion": "acc-t-prod",
            "model_version_produccion": "vlargo",
            "kmeans_window_days": 252,
            "kmeans_step_days": 21,
        }
    )


@pytest.fixture
def obs_kmeans(ajustes) -> pd.DataFrame:
    """Observaciones instrumento x ventana con índices, ETFs y acciones sintéticos."""
    rng = np.random.default_rng(9)
    fechas = pd.bdate_range("2000-01-03", periods=2200)
    vols = {"^GSPC": 0.01, "SPY": 0.01, "^IXIC": 0.014, "MSFT": 0.017, "NVDA": 0.032}
    vols |= {"WALMEX.MX": 0.015}
    precios = {
        t: pd.Series(100 * np.exp(np.cumsum(rng.normal(0.0003, v, len(fechas)))), index=fechas)
        for t, v in vols.items()
    }
    cetes = pd.Series(7.0, index=pd.date_range("1999-01-05", "2010-12-31", freq="W-TUE"))
    return construir_observaciones(precios, cetes, ajustes)


@pytest.fixture
def contexto_acciones() -> ContextoMC:
    """Contexto de índices (igual que en la referencia) más acciones."""
    acc = ContextoAcciones(
        cuantiles_anio1=Q_ACC,
        cuantiles_base={t: {"q10": -0.25, "q50": 0.1, "q90": 0.45} for t in ACCIONES},
        alternativas={"MSFT": "modelo", "NVDA": "baseline", "WALMEX.MX": "baseline"},
        fechas_condiciones={t: "2026-11-27" for t in ACCIONES},
        monedas={"MSFT": "USD", "NVDA": "USD", "WALMEX.MX": "MXN"},
        version="acc-x",
    )
    return ContextoMC(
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
        acciones=acc,
    )


# ------------------------------------------------------------ variables, purga y baseline
def test_columnas_acciones_sin_indicador_de_indice(largo, ajustes):
    cols = columnas_acciones(largo, ajustes)
    assert COLUMNA_INDICADOR not in cols
    assert "rsi_14" in cols and "close" not in cols and "tasa_objetivo" not in cols
    assert [c for c in cols if c.startswith("accion_")] == [indicador_accion(t) for t in ACCIONES]
    assert indicador_accion("WALMEX.MX") == "accion_WALMEXMX"
    datos = preparar_dataset_acciones(largo, cols, ajustes)
    assert set(datos["ticker"]) == set(ACCIONES)  # los índices no entran
    for t in ACCIONES:
        fila = datos[datos["ticker"] == t]
        assert (fila[indicador_accion(t)] == 1).all()
        assert fila[[indicador_accion(o) for o in ACCIONES if o != t]].sum().sum() == 0


def test_fin_target_en_calendario_propio(largo, ajustes):
    cols = columnas_acciones(largo, ajustes)
    datos = preparar_dataset_acciones(largo, cols, ajustes)
    w = largo[largo["ticker"] == "WALMEX.MX"].sort_index()
    fila = datos[datos["ticker"] == "WALMEX.MX"].iloc[10]
    pos = w.index.get_loc(fila["fecha"])
    assert fila[COLUMNA_FIN_TARGET] == w.index[pos + 252]


def test_purga_exacta_train_test_y_folds(largo, ajustes):
    cols = columnas_acciones(largo, ajustes)
    datos = preparar_dataset_acciones(largo, cols, ajustes)
    tr, te = separar_train_test_acciones(datos, ajustes)
    inicio = pd.Timestamp(ajustes.ml_acciones_test_inicio)
    assert (tr[COLUMNA_FIN_TARGET] < inicio).all()
    assert te["fecha"].min() >= inicio
    assert te["fecha"].max() <= pd.Timestamp(ajustes.ml_acciones_test_fin)
    folds = folds_purgados(tr, 2, 252, 120)
    assert len(folds) == 2
    for i_tr, i_va in folds:
        inicio_va = tr["fecha"].iloc[i_va].min()
        assert (tr[COLUMNA_FIN_TARGET].iloc[i_tr] < inicio_va).all()
        assert tr["fecha"].iloc[i_tr].max() < inicio_va
        # Fechas únicas: una fecha nunca queda en train y validación a la vez.
        assert not set(tr["fecha"].iloc[i_tr]) & set(tr["fecha"].iloc[i_va])


def test_baseline_acciones_sin_look_ahead(largo, ajustes):
    base = baseline_acciones(largo, ajustes)
    assert set(base.series) == set(ACCIONES)
    w = largo[largo["ticker"] == "WALMEX.MX"].sort_index()
    y = w["target_ret_12m"]
    i = 900
    fecha = w.index[i]
    pred = base.predecir("WALMEX.MX", pd.DatetimeIndex([fecha])).iloc[0]
    esperado = y.iloc[: i - 252 + 1].quantile(0.5)
    assert pred["q50"] == pytest.approx(esperado)
    # Cambiar los targets posteriores a i - 252 no cambia la predicción en i.
    y2 = y.copy()
    y2.iloc[i - 251 :] = 99.0
    tabla = cuantiles_historicos(y2, ajustes.ml_quantiles, 252, None, 50)
    assert tabla.loc[fecha, "q50"] == pytest.approx(esperado)


def test_elegir_alternativas_por_validacion():
    val = {
        "MSFT": {"baseline": {"pinball_media": 0.05}, "modelo": {"pinball_media": 0.04}},
        "NVDA": {"baseline": {"pinball_media": 0.08}, "modelo": {"pinball_media": 0.09}},
        "WALMEX.MX": {"baseline": {"pinball_media": 0.03}, "modelo": None},
    }
    assert elegir_alternativas(val, ACCIONES) == {
        "MSFT": "modelo",
        "NVDA": "baseline",
        "WALMEX.MX": "baseline",
    }


# ------------------------------------------------------------ entrenamiento de punta a punta
def test_entrenamiento_evaluado_y_produccion(largo, ajustes, obs_kmeans, capsys):
    solo_val = ejecutar_acciones(largo, ajustes, evaluar=False)
    assert solo_val["test"] is None and solo_val["metadata"] is None
    assert not directorio_version(ajustes, "acc-t").exists()

    salida = ejecutar_acciones(largo, ajustes)
    _imprimir_validacion(salida["validacion"])
    _imprimir_test(salida["test"])
    assert "Test (única evaluación" in capsys.readouterr().out
    meta = cargar_metadata(directorio_version(ajustes, "acc-t"))
    assert meta["tipo"] == "evaluado" and "ADR-008" in meta["nota_adr008"]
    assert "supervivencia" in meta["nota_sesgo"]
    assert meta["monedas"]["WALMEX.MX"] == "MXN" and meta["monedas"]["NVDA"] == "USD"
    assert meta["validacion"]["gap"] == 252 and meta["periodos"]["purga_fechas"] == 252
    assert set(meta["mejores_hiperparametros"]) == {"q10", "q50", "q90"}
    assert meta["periodos"]["train"]["fin"] < meta["periodos"]["test"]["inicio"]
    # Elección por validación (no por test), por acción.
    for t in ACCIONES:
        v = meta["metricas_validacion"][t]
        esperado = (
            "modelo"
            if v["modelo"]["pinball_media"] < v["baseline"]["pinball_media"]
            else "baseline"
        )
        assert meta["alternativa_por_accion"][t] == esperado
        mt = meta["metricas_test"][t]
        assert mt["alternativa_elegida"] == esperado and "baseline" in mt
        # El modelo solo se evalúa en test donde se eligió.
        assert ("modelo" in mt) == (esperado == "modelo")
        for k in ("rmse_log", "r2_log", "pinball_q10", "pinball_media", "cobertura_p10_p90"):
            assert k in mt["baseline"]
    assert (directorio_version(ajustes, "acc-t") / "baseline.joblib").exists()

    prod = ejecutar_produccion_acciones(largo, ajustes, obs_kmeans)
    carpeta = directorio_version(ajustes, "acc-t-prod")
    for archivo in (
        "kmeans.joblib",
        "perfiles_riesgo.csv",
        "kmeans_metricas.csv",
        "baseline.joblib",
    ):
        assert (carpeta / archivo).exists()
    mp = cargar_metadata(carpeta)
    assert mp["tipo"] == "produccion" and mp["basado_en"] == "acc-t"
    assert mp["variables"] == meta["variables"]
    assert mp["mejores_hiperparametros"] == meta["mejores_hiperparametros"]
    assert mp["alternativa_por_accion"] == meta["alternativa_por_accion"]
    assert mp["periodo_entrenamiento"]["fin"] > meta["periodos"]["test"]["fin"]
    assert mp["metricas_reportadas"]["fuente"] == "acc-t"
    assert set(prod["ejemplos"]) == set(ACCIONES)
    assert prod["ejemplos"]["WALMEX.MX"]["moneda"] == "MXN"

    ctx = cargar_contexto_acciones(ajustes, largo)
    assert ctx.version == "acc-t-prod" and set(ctx.cuantiles_anio1) == set(ACCIONES)
    km = cargar_kmeans_acciones(ajustes)
    assert set(ACCIONES) <= set(km["perfiles"]["instrumento"])


def test_cargar_contexto_con_y_sin_acciones(largo, ajustes, obs_kmeans):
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

    sin = cargar_contexto(ajustes, incluir_corto=False)
    assert sin.acciones is None and "FileNotFoundError" in sin.error_acciones
    assert simular(10_000, 2, "SPY", n_sims=300, settings=ajustes, contexto=sin)["p50"] > 0
    with pytest.raises(InstrumentoNoDisponibleError, match="NVDA"):
        simular(10_000, 2, "NVDA", settings=ajustes, contexto=sin)
    assert not any(i["disponible"] for i in instrumentos_disponibles(sin, ajustes)[-3:])

    ejecutar_acciones(largo, ajustes)
    ejecutar_produccion_acciones(largo, ajustes, obs_kmeans)
    con = cargar_contexto(ajustes, incluir_corto=False)
    assert con.error_acciones is None and con.acciones.version == "acc-t-prod"
    r = simular(10_000, 3, "WALMEX.MX", n_sims=500, settings=ajustes, contexto=con)
    assert r["moneda"] == "MXN" and r["version_modelo"] == "acc-t-prod"
    # Las simulaciones de índices no cambian al cargar las acciones.
    a = simular(10_000, 3, "QQQ", n_sims=500, semilla=1, settings=ajustes, contexto=sin)
    b = simular(10_000, 3, "QQQ", n_sims=500, semilla=1, settings=ajustes, contexto=con)
    assert a == b


# ------------------------------------------------------------ K-Means con acciones
def test_kmeans_con_acciones(ajustes, obs_kmeans):
    assert set(ACCIONES) <= set(obs_kmeans["instrumento"])
    km = entrenar_kmeans_acciones(ajustes, obs_kmeans)
    asignacion = km["asignacion"].set_index("instrumento")
    assert set(ACCIONES) | {ajustes.cetes_instrument} <= set(asignacion.index)
    assert asignacion.loc[ajustes.cetes_instrument, "perfil"] == "conservador"
    assert km["k"] in set(km["tabla_k"]["k"])
    assert {"inercia", "silueta", "davies_bouldin"} <= set(km["tabla_k"].columns)
    assert not km["observaciones"][VARIABLES].isna().any().any()
    assert km["comparacion_previa"]["version_previa"] == "vlargo"
    # k fijado por interpretabilidad; el óptimo por métricas se sigue reportando.
    assert km["k"] == ajustes.kmeans_k_acciones == 3
    assert km["k_optimo"] in set(km["tabla_k"]["k"]) and "interpretabilidad" in km["razon"]
    assert km["ajuste_sin_acciones"] is True


def test_ajuste_sin_acciones_no_mueve_centroides(ajustes, obs_kmeans):
    """Con `obs_ajuste`, las acciones se clasifican pero no cambian el K-Means."""
    from ml import clustering

    base = obs_kmeans[~obs_kmeans["instrumento"].isin(ACCIONES)]
    solo_base = clustering.ajustar_perfiles(base, 3, ajustes.ml_seed)
    con_acciones = clustering.ajustar_perfiles(obs_kmeans, 3, ajustes.ml_seed, base)
    np.testing.assert_allclose(
        solo_base["kmeans"].cluster_centers_, con_acciones["kmeans"].cluster_centers_
    )
    assert set(ACCIONES) <= set(con_acciones["asignacion"]["instrumento"])


# ------------------------------------------------------------ Monte Carlo de acciones
@pytest.mark.parametrize("accion", ACCIONES)
def test_simular_accion_esquema(contexto_acciones, settings, accion):
    r = simular(10_000, 3, accion, n_sims=2000, settings=settings, contexto=contexto_acciones)
    assert r["instrumento"] == accion and r["indice"] is None and r["tipo"] == "accion"
    assert r["p10"] <= r["p50"] <= r["p90"] and 0 <= r["prob_perdida"] <= 1
    assert r["nota_sesgo"] == NOTA_SESGO_ACCION and "supervivencia" in r["nota_sesgo"]
    assert r["version_modelo"] == "acc-x"
    assert r["cuantiles_anio1_simple"]["q50"] == pytest.approx(np.expm1(Q_ACC[accion]["q50"]))
    assert r["cuantiles_siguientes_simple"]["q50"] == pytest.approx(np.expm1(0.1))
    assert r["alternativa_anio1"] == contexto_acciones.acciones.alternativas[accion]
    if accion == "WALMEX.MX":
        assert r["moneda"] == "MXN" and "MXN" in r["nota_moneda"]
    else:
        assert r["moneda"] == "USD" and "USD" in r["nota_moneda"]
    assert "dividendos" in r["nota_moneda"]


def test_simular_accion_errores_y_mayusculas(contexto_acciones, settings):
    a = simular(10_000, 2, "walmex.mx", n_sims=500, settings=settings, contexto=contexto_acciones)
    assert a["instrumento"] == "WALMEX.MX"
    with pytest.raises(HorizonteNoDisponibleError, match="largo_12m"):
        simular(
            10_000, 1, "MSFT", horizonte="corto_3m", settings=settings, contexto=contexto_acciones
        )
    sin = ContextoMC(contexto_acciones.cuantiles_modelo, contexto_acciones.cuantiles_base, 7.0)
    sin.error_acciones = "FileNotFoundError: no existe"
    with pytest.raises(InstrumentoNoDisponibleError, match="no existe"):
        simular(10_000, 1, "MSFT", settings=settings, contexto=sin)
    assert issubclass(InstrumentoNoDisponibleError, ValueError)


# Valores de referencia de tests/ml/test_corto.py (antes de agregar acciones).
REFERENCIA_LARGO = {
    ("SPY", 3): (8095.300939762662, 12143.038874235022, 17470.179097140557, 0.265),
    ("QQQ", 4.5): (7764.999158657467, 13476.447223145966, 22261.55943723922, 0.243),
    ("CETES28", 2): (11520.689776643958,) * 3 + (0.0,),
}


@pytest.mark.parametrize(("inst", "plazo"), list(REFERENCIA_LARGO))
def test_indices_identicos_con_acciones_cargadas(contexto_acciones, settings, inst, plazo):
    r = simular(
        10_000, plazo, inst, n_sims=4000, semilla=7, settings=settings, contexto=contexto_acciones
    )
    p10, p50, p90, prob = REFERENCIA_LARGO[(inst, plazo)]
    assert (r["p10"], r["p50"], r["p90"], r["prob_perdida"]) == (p10, p50, p90, prob)
    assert r["nota_sesgo"] is None
    assert "tipo" not in r and "moneda" not in r and "alternativa_anio1" not in r


def test_instrumentos_disponibles(contexto_acciones, settings):
    lista = instrumentos_disponibles(contexto_acciones, settings)
    por = {i["instrumento"]: i for i in lista}
    assert set(settings.yf_tickers) | {settings.cetes_instrument} | set(ACCIONES) == set(por)
    assert por["WALMEX.MX"]["moneda"] == "MXN" and por["WALMEX.MX"]["tipo"] == "accion"
    assert por["NVDA"]["horizontes"] == ["largo_12m"] and por["NVDA"]["disponible"]
    assert por["MSFT"]["alternativa"] == "modelo"
    assert por["SPY"]["indice"] == "^GSPC" and por["SPY"]["nota_sesgo"] is None
    assert por["CETES28"]["moneda"] == "MXN"
    sin = instrumentos_disponibles(None, settings)
    assert not any(i["disponible"] for i in sin)


def test_indicadores_acciones():
    df = pd.DataFrame({"ticker": ["MSFT", "NVDA", "WALMEX.MX", "^GSPC"]})
    out = agregar_indicadores_acciones(df, ACCIONES)
    assert out[[indicador_accion(t) for t in ACCIONES]].sum(axis=1).tolist() == [1, 1, 1, 0]
