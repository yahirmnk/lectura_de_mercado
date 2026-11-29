"""Fixtures sintéticas para las pruebas del ETL (sin red)."""

import numpy as np
import pandas as pd
import pytest

from core.config import Settings


@pytest.fixture
def settings(tmp_path) -> Settings:
    """Configuración aislada: no lee .env y escribe en un directorio temporal."""
    return Settings(_env_file=None, data_dir=str(tmp_path), banxico_token="", fred_api_key="")


@pytest.fixture
def precios() -> pd.DataFrame:
    """Precios diarios sintéticos (caminata aleatoria) en días hábiles."""
    rng = np.random.default_rng(42)
    fechas = pd.bdate_range("2015-01-01", periods=900)
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.01, len(fechas))))
    return pd.DataFrame(
        {"open": close, "high": close, "low": close, "close": close, "volume": 1.0},
        index=pd.DatetimeIndex(fechas, name="fecha"),
    )


@pytest.fixture
def macro() -> dict[str, pd.Series]:
    """Series macro sintéticas con sus frecuencias reales (mensual, semanal, diaria)."""
    mensual = pd.date_range("2013-01-01", "2019-12-01", freq="MS")
    semanal = pd.date_range("2014-01-07", "2019-12-31", freq="W-TUE")
    diario = pd.bdate_range("2014-01-01", "2019-12-31")
    return {
        "inpc": pd.Series(100 * 1.003 ** np.arange(len(mensual)), index=mensual, name="inpc"),
        "fed_funds": pd.Series(np.linspace(0.1, 2.4, len(mensual)), index=mensual),
        "cetes28": pd.Series(np.linspace(3.0, 8.0, len(semanal)), index=semanal),
        "tasa_objetivo": pd.Series(np.linspace(3.0, 8.25, len(diario)), index=diario),
        "tipo_cambio_fix": pd.Series(np.linspace(13.0, 19.0, len(diario)), index=diario),
        "us10y": pd.Series(np.linspace(2.0, 3.0, len(diario)), index=diario),
    }
