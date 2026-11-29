"""Pruebas de GET /mercado/resumen con series sintéticas en un data/ temporal."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from api.services.mercado import armar_resumen, cambio_12m, inflacion_anual
from core.config import Settings


def _escribir(directorio: Path, nombre: str, df: pd.DataFrame) -> None:
    """Guarda una serie con índice `fecha`."""
    directorio.mkdir(parents=True, exist_ok=True)
    df.index.name = "fecha"
    df.to_parquet(directorio / f"{nombre}.parquet")


@pytest.fixture
def series_sinteticas(settings_api: Settings) -> Path:
    """INPC con 4 % anual, CETES 7 %, FIX, objetivo y cierres diarios con 10 % anual."""
    d = Path(settings_api.data_dir) / "processed" / "series"
    meses = pd.date_range("2022-01-01", "2026-10-01", freq="MS")
    _escribir(d, "inpc", pd.DataFrame({"inpc": 100 * 1.04 ** (np.arange(len(meses)) / 12)}, meses))
    semanas = pd.date_range("2022-01-06", "2026-11-26", freq="7D")
    _escribir(d, "cetes28", pd.DataFrame({"cetes28": np.full(len(semanas), 7.0)}, semanas))
    _escribir(d, "tasa_objetivo", pd.DataFrame({"tasa_objetivo": [7.25]}, semanas[-1:]))
    dias = pd.bdate_range("2024-01-02", "2026-11-27")
    _escribir(
        d, "tipo_cambio_fix", pd.DataFrame({"tipo_cambio_fix": np.full(len(dias), 19.5)}, dias)
    )
    precio = 100 * 1.10 ** (np.arange(len(dias)) / 252)
    for nombre in ("GSPC", "IXIC", "SPY", "VIX"):
        _escribir(d, nombre, pd.DataFrame({"close": precio}, dias))
    return d


def test_resumen_mercado(client: TestClient, series_sinteticas: Path) -> None:
    r = client.get("/mercado/resumen", params={"desde": 2024})
    assert r.status_code == 200, r.text
    d = r.json()
    ind = d["indicadores"]
    assert ind["inflacion_anual"] == pytest.approx(0.04, abs=1e-6)
    assert ind["inflacion_fecha"] == "2026-10-01"
    assert ind["cetes28"] == 7.0
    assert ind["tasa_real"] == pytest.approx(1.07 / 1.04 - 1)
    assert ind["tasa_objetivo"] == 7.25 and ind["tipo_cambio"] == 19.5
    claves = [c["clave"] for c in d["cotizaciones"]]
    assert claves == ["^GSPC", "^IXIC", "SPY", "^VIX"]  # faltantes (VOO, QQQ) se omiten
    sp = d["cotizaciones"][0]
    assert sp["etiqueta"] == "S&P500" and sp["fecha"] == "2026-11-27"
    assert sp["rendimiento_12m"] == pytest.approx(0.10, abs=0.01)
    assert d["historia"][0]["fecha"] == "2024-01-01"
    con_inflacion = [h for h in d["historia"] if h["inflacion_anual"] is not None]
    assert con_inflacion[-1]["inflacion_anual"] == pytest.approx(0.04, abs=1e-6)
    assert d["historia"][-1]["fecha"] == "2026-11-01"  # mes con CETES pero sin INPC aún
    assert d["fecha_datos"] == "2026-11-27"


def test_resumen_sin_series_503(client: TestClient) -> None:
    r = client.get("/mercado/resumen")
    assert r.status_code == 503
    assert "ETL" in r.json()["detail"]


def test_resumen_desde_invalido_422(client: TestClient) -> None:
    assert client.get("/mercado/resumen", params={"desde": 1900}).status_code == 422


def test_funciones_puras() -> None:
    fechas = pd.date_range("2024-01-01", periods=25, freq="MS")
    inpc = pd.Series(100 * 1.05 ** (np.arange(25) / 12), fechas)
    assert inflacion_anual(inpc).iloc[-1] == pytest.approx(0.05)
    assert cambio_12m(inpc) == pytest.approx(0.05)
    assert cambio_12m(inpc.iloc[:5]) is None
    with pytest.raises(Exception, match="ETL"):
        armar_resumen({}, 2000)
