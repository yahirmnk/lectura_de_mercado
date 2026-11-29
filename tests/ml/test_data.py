"""Partición temporal y folds walk-forward por fecha (sin traslape ni mezcla)."""

import numpy as np
import pandas as pd
import pytest

from ml.data import (
    COLUMNA_INDICADOR,
    columnas_conjunto,
    folds_por_fecha,
    indice_de_instrumento,
    preparar_dataset,
    separar_train_test,
    ultima_fila_features,
)


def test_columnas_conjunto_excluye_targets_niveles_y_tasa(apilado, settings):
    a = columnas_conjunto(apilado, "A", settings)
    b = columnas_conjunto(apilado, "B", settings)
    c = columnas_conjunto(apilado, "C", settings)
    for cols in (a, b, c):
        assert not any(col.startswith("target_") for col in cols)
        assert not {"ticker", "close", "inpc", "tipo_cambio_fix"} & set(cols)
        assert COLUMNA_INDICADOR in cols
    assert "tasa_objetivo" in a and "tasa_objetivo" not in b
    assert "spread_cetes_objetivo" not in b
    assert "cetes28" in b and "cetes28" not in c
    with pytest.raises(ValueError):
        columnas_conjunto(apilado, "Z", settings)


def test_mapeo_etf_a_indice(settings):
    assert indice_de_instrumento("SPY", settings) == "^GSPC"
    assert indice_de_instrumento("VOO", settings) == "^GSPC"
    assert indice_de_instrumento("QQQ", settings) == "^IXIC"
    assert indice_de_instrumento("^IXIC", settings) == "^IXIC"
    with pytest.raises(ValueError):
        indice_de_instrumento("XYZ", settings)


def test_preparar_dataset_solo_indices_sin_nulos(apilado, settings):
    extra = apilado[apilado["ticker"] == "^GSPC"].assign(ticker="SPY")
    cols = columnas_conjunto(apilado, "A", settings)
    datos = preparar_dataset(pd.concat([apilado, extra]), cols, settings)
    assert set(datos["ticker"]) == {"^GSPC", "^IXIC"}
    assert not datos[[*cols, settings.ml_target]].isna().any().any()
    assert datos["fecha"].is_monotonic_increasing


def test_separar_train_test_con_purga():
    fechas = pd.bdate_range("2000-01-03", periods=2500)
    apiladas = fechas.append(fechas)  # dos índices: fechas repetidas
    train, test = separar_train_test(apiladas, test_anios=2.0, purga=252)
    unicas = pd.DatetimeIndex(sorted(set(fechas)))
    pos_fin_train = unicas.get_loc(train.max())
    pos_ini_test = unicas.get_loc(test.min())
    assert pos_ini_test - pos_fin_train - 1 == 252  # 252 fechas de purga exactas
    assert train.max() < test.min()
    assert not set(train) & set(test)
    # El target (t + 252) de la última fecha de train se realiza antes del test.
    assert unicas[pos_fin_train + 252] < test.min()
    assert test.max() == unicas[-1]
    assert (test.max() - test.min()).days <= 2 * 366


def test_folds_por_fecha_gap_y_filas_por_fecha():
    fechas = pd.bdate_range("2000-01-03", periods=3000)
    filas = pd.DatetimeIndex(np.sort(np.concatenate([fechas.values, fechas.values])))
    folds = folds_por_fecha(filas, n_splits=4, gap=252, test_size=400)
    unicas = pd.DatetimeIndex(sorted(set(fechas)))
    anterior_fin = None
    assert len(folds) == 4
    for idx_tr, idx_va in folds:
        f_tr, f_va = filas[idx_tr], filas[idx_va]
        assert not set(f_tr) & set(f_va)
        # Las dos filas (una por índice) de cada fecha quedan en el mismo lado.
        assert len(idx_tr) == 2 * f_tr.nunique()
        assert len(idx_va) == 2 * f_va.nunique() == 800
        hueco = unicas.get_loc(f_va.min()) - unicas.get_loc(f_tr.max()) - 1
        assert hueco == 252
        assert f_tr.max() < f_va.min()
        assert f_tr.min() == unicas[0]  # walk-forward expansivo
        if anterior_fin is not None:
            assert f_va.min() > anterior_fin
        anterior_fin = f_va.max()


def test_folds_sin_traslape_con_test():
    fechas = pd.bdate_range("2000-01-03", periods=3500)
    train, test = separar_train_test(fechas, test_anios=2.0, purga=252)
    folds = folds_por_fecha(train, n_splits=3, gap=252, test_size=300)
    for idx_tr, idx_va in folds:
        assert train[idx_tr].max() < test.min()
        assert train[idx_va].max() < test.min()


def test_mismas_ventanas_validacion_para_conjuntos_anidados():
    largo = pd.bdate_range("1995-01-02", "2015-12-31")
    corto = largo[largo >= "2005-01-03"]
    f_largo = folds_por_fecha(largo, 3, 252, 300)
    f_corto = folds_por_fecha(corto, 3, 252, 300)
    for (_, va_l), (_, va_c) in zip(f_largo, f_corto, strict=True):
        assert largo[va_l].equals(corto[va_c])


def test_ultima_fila_features(apilado, settings):
    cols = columnas_conjunto(apilado, "B", settings)
    fecha, fila = ultima_fila_features(apilado, "^IXIC", cols)
    assert fecha == apilado.index.max()
    assert list(fila.columns) == cols
    assert fila[COLUMNA_INDICADOR].iloc[0] == 1
