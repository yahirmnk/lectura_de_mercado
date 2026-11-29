"""Fixtures sintéticas para las pruebas de ML (sin red ni archivos reales)."""

import numpy as np
import pandas as pd
import pytest

from core.config import Settings


@pytest.fixture
def settings(tmp_path) -> Settings:
    """Configuración aislada: no lee .env y escribe en un directorio temporal."""
    return Settings(
        _env_file=None,
        data_dir=str(tmp_path / "data"),
        models_dir=str(tmp_path / "models"),
        model_version="test",
        s3_upload_enabled=False,
    )


@pytest.fixture
def apilado() -> pd.DataFrame:
    """Dos índices sintéticos apilados (formato largo) con variables y target a 12 m."""
    rng = np.random.default_rng(0)
    fechas = pd.bdate_range("2000-01-03", periods=2000)
    partes = []
    for ticker, mu in (("^GSPC", 0.0003), ("^IXIC", 0.0004)):
        log_close = np.cumsum(rng.normal(mu, 0.01, len(fechas)))
        close = pd.Series(100 * np.exp(log_close), index=fechas)
        df = pd.DataFrame(index=pd.DatetimeIndex(fechas, name="fecha"))
        df["ticker"] = ticker
        df["close"] = close
        df["ret_12m"] = np.log(close) - np.log(close.shift(252))
        df["vol_1m"] = np.log(close).diff().rolling(21).std() * np.sqrt(252)
        df["cetes28"] = np.linspace(10, 5, len(fechas))
        df["tasa_objetivo"] = np.linspace(10, 5, len(fechas))
        df["spread_cetes_objetivo"] = 0.1
        df["inpc"] = np.linspace(80, 120, len(fechas))
        df["tipo_cambio_fix"] = np.linspace(10, 20, len(fechas))
        df["outlier_ret_1d"] = False
        df["target_ret_12m"] = np.log(close.shift(-252)) - np.log(close)
        df["target_ret_1m"] = np.log(close.shift(-21)) - np.log(close)
        partes.append(df)
    return pd.concat(partes)
