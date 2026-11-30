"""Pruebas de GET /estrategia/backtest y de `estrategia_disponible` en /salud."""

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

import api.main as api_main
from api.schemas.comun import AVISO
from api.services.estado import EstadoModelos
from core.config import Settings
from tests.api.conftest import _montar, contexto_falso, metadata_falsa

ACTIVOS = ("^GSPC", "^IXIC")


def _serie(rend: float, sharpe: float | None, operaciones: int = 1) -> dict[str, Any]:
    """Bloque de métricas de una serie."""
    return {
        "n_meses": 35,
        "rendimiento_anualizado": rend,
        "volatilidad_anualizada": 0.12,
        "sharpe": sharpe,
        "caida_maxima": -0.12,
        "operaciones": operaciones,
        "operaciones_por_anio": operaciones / 3,
        "pct_meses_invertido": 1.0 if operaciones else 0.0,
        "rendimiento_acumulado": rend * 3,
    }


def _periodo(inicio: str, fin: str, base: float) -> dict[str, Any]:
    """Métricas de un periodo en MXN y USD (USD un punto más bajo)."""
    return {
        "inicio": inicio,
        "fin": fin,
        "n_meses": 35,
        **{
            moneda: {
                "estrategia": _serie(base - d, 0.53),
                "comprar_mantener": _serie(base - d, 0.53),
                "cetes": _serie(0.10 - d, None, 0),
            }
            for moneda, d in (("MXN", 0.0), ("USD", 0.01))
        },
    }


def _curva(valor_final: float) -> list[dict[str, Any]]:
    """Curva de tres puntos base 100."""
    return [
        {"fecha": "2022-11-30", "estrategia": 100.0, "comprar_mantener": 100.0, "cetes": 100.0},
        {
            "fecha": "2022-12-30",
            "estrategia": 95.0,
            "comprar_mantener": 95.0,
            "cetes": 100.8,
            "invertido": True,
        },
        {
            "fecha": "2023-01-31",
            "estrategia": valor_final,
            "comprar_mantener": valor_final,
            "cetes": 101.6,
            "invertido": True,
        },
    ]


def resultados_falsos() -> dict[str, Any]:
    """Estructura de `cargar_resultados_estrategia` con dos activos."""
    metricas = {
        t: {
            "validacion": _periodo("2004-12-31", "2022-08-31", 0.11),
            "test": _periodo("2022-11-25", "2025-11-25", 0.17),
        }
        for t in ACTIVOS
    }
    curvas = {
        t: {p: {"MXN": _curva(103.0), "USD": _curva(102.0)} for p in ("validacion", "test")}
        for t in ACTIVOS
    }
    rejilla = {
        t: [
            {"horizonte": "1m", "umbral": u, "sharpe": 0.4, "operaciones": 3, "puntaje": 0.41}
            for u in (-0.135, -0.13)
        ]
        for t in ACTIVOS
    }
    metadata = {"version": "estrategia-v1", "rejilla_validacion": rejilla}
    return {
        "version": "estrategia-v1",
        "activo_principal": "^GSPC",
        "activos": list(ACTIVOS),
        "eleccion": {
            "^GSPC": {
                "horizonte": "1m",
                "umbral": -0.13,
                "puntaje_validacion": 0.459,
                "sharpe_validacion": 0.459,
            },
            "^IXIC": {
                "horizonte": "1m",
                "umbral": -0.135,
                "puntaje_validacion": 0.55,
                "sharpe_validacion": 0.557,
            },
        },
        "metricas": metricas,
        "curvas": curvas,
        "supuestos": {"senal": "invertido si P10 > umbral", "costos": "0.1% por operación"},
        "conclusion": {t: f"{t}: test: empata en rendimiento y empata en Sharpe." for t in ACTIVOS},
        "nota_adr008": "ADR-008: test evaluado una sola vez.",
        "configuracion": {"conjunto_variables": "T"},
        "metadata": metadata,
    }


@pytest.fixture
def client_estrategia(
    monkeypatch: pytest.MonkeyPatch, settings_api: Settings, sesiones: sessionmaker[Session]
) -> Iterator[TestClient]:
    """Cliente con modelo falso y resultados del backtest en memoria."""
    estado = EstadoModelos(
        contexto=contexto_falso(), metadata=metadata_falsa(), estrategia=resultados_falsos()
    )
    _montar(monkeypatch, settings_api, sesiones, estado)
    with TestClient(api_main.app) as c:
        yield c
    api_main.app.dependency_overrides.clear()


def test_backtest_default_mxn(client_estrategia: TestClient) -> None:
    r = client_estrategia.get("/estrategia/backtest")
    assert r.status_code == 200
    datos = r.json()
    assert datos["ticker"] == "^GSPC" and datos["moneda"] == "MXN"
    assert datos["version"] == "estrategia-v1"
    assert datos["activos"] == list(ACTIVOS)
    assert datos["eleccion"]["umbral"] == -0.13
    test = datos["metricas"]["test"]
    assert test["inicio"] == "2022-11-25" and test["n_meses"] == 35
    assert test["estrategia"]["rendimiento_anualizado"] == pytest.approx(0.17)
    assert test["cetes"]["sharpe"] is None
    assert len(datos["curvas"]["test"]) == 3
    assert datos["curvas"]["test"][0]["invertido"] is None
    assert datos["curvas"]["test"][-1]["estrategia"] == 103.0
    assert len(datos["rejilla_validacion"]) == 2
    assert {"horizonte", "umbral", "sharpe", "operaciones", "puntaje"} <= set(
        datos["rejilla_validacion"][0]
    )
    assert "empata" in datos["conclusion"] and "umbral P10 > -13.0%" in datos["conclusion"]
    assert "MXN." in datos["conclusion"] and "+17.00% anual" in datos["conclusion"]
    assert datos["supuestos"]["costos"] == "0.1% por operación"
    assert datos["nota_adr008"].startswith("ADR-008")
    assert datos["aviso"] == AVISO


def test_backtest_usd_ixic(client_estrategia: TestClient) -> None:
    r = client_estrategia.get("/estrategia/backtest", params={"ticker": "^IXIC", "moneda": "USD"})
    assert r.status_code == 200
    datos = r.json()
    assert datos["ticker"] == "^IXIC" and datos["moneda"] == "USD"
    assert datos["eleccion"]["umbral"] == -0.135
    assert datos["metricas"]["test"]["estrategia"]["rendimiento_anualizado"] == pytest.approx(0.16)
    assert datos["curvas"]["validacion"][-1]["estrategia"] == 102.0
    # La conclusión usa las cifras de la moneda pedida (USD), no las de MXN.
    c = datos["conclusion"]
    assert "USD (aproximado: CETES sigue en MXN" in c and "umbral P10 > -13.5%" in c
    assert "+16.00% anual" in c and "+17.00%" not in c


def test_backtest_conclusion_en_ingles(client_estrategia: TestClient) -> None:
    r = client_estrategia.get(
        "/estrategia/backtest", params={"ticker": "^IXIC", "moneda": "USD", "idioma": "en"}
    )
    assert r.status_code == 200
    datos = r.json()
    c = datos["conclusion"]
    assert datos["idioma"] == "en"
    assert c.startswith("Horizon") and "threshold P10 > -13.5%" in c
    assert "USD (approximate: CETES stays in MXN" in c and "+16.00% per year" in c
    assert "buy-and-hold" in c and "in Sharpe" in c
    for palabra in ("anual", "umbral", "estrategia", "comprar", "empata", "gana"):
        assert palabra not in c
    assert client_estrategia.get("/estrategia/backtest", params={"idioma": "fr"}).status_code == 422


def test_backtest_conclusion_en_ingles_vacia_si_faltan_campos(
    client_estrategia: TestClient,
) -> None:
    estado = api_main.app.state.modelos
    del estado.estrategia["metricas"]["^IXIC"]["test"]["USD"]["estrategia"]["caida_maxima"]
    r = client_estrategia.get(
        "/estrategia/backtest", params={"ticker": "^IXIC", "moneda": "USD", "idioma": "en"}
    )
    assert r.status_code == 200 and r.json()["conclusion"] == ""


def test_backtest_conclusion_guardada_si_faltan_campos(client_estrategia: TestClient) -> None:
    estado = api_main.app.state.modelos
    del estado.estrategia["metricas"]["^IXIC"]["test"]["USD"]["estrategia"]["caida_maxima"]
    r = client_estrategia.get("/estrategia/backtest", params={"ticker": "^IXIC", "moneda": "USD"})
    assert r.status_code == 200 and r.json()["conclusion"].startswith("^IXIC")


def test_backtest_rejilla_en_lista_se_filtra(
    client_estrategia: TestClient,
) -> None:
    estado = api_main.app.state.modelos
    estado.estrategia["metadata"]["rejilla_validacion"] = [
        {"ticker": "^GSPC", "horizonte": "1m", "umbral": -0.13, "sharpe": 0.4},
        {"ticker": "^IXIC", "horizonte": "3m", "umbral": -0.1, "sharpe": 0.5},
    ]
    datos = client_estrategia.get("/estrategia/backtest", params={"ticker": "^IXIC"}).json()
    assert [f["horizonte"] for f in datos["rejilla_validacion"]] == ["3m"]


@pytest.mark.parametrize(
    "params", [{"ticker": "MSFT"}, {"moneda": "EUR"}, {"ticker": "^GSPC", "moneda": "mxn"}]
)
def test_backtest_422(client_estrategia: TestClient, params: dict[str, str]) -> None:
    r = client_estrategia.get("/estrategia/backtest", params=params)
    assert r.status_code == 422


def test_backtest_422_mensaje_ticker(client_estrategia: TestClient) -> None:
    r = client_estrategia.get("/estrategia/backtest", params={"ticker": "NVDA"})
    assert "^GSPC" in r.json()["detail"] and "^IXIC" in r.json()["detail"]


def test_backtest_503_sin_artefactos(client_sin_modelo: TestClient) -> None:
    r = client_sin_modelo.get("/estrategia/backtest")
    assert r.status_code == 503
    assert "El backtest aún no se ha generado" in r.json()["detail"]


def test_salud_estrategia_disponible(client_estrategia: TestClient) -> None:
    assert client_estrategia.get("/salud").json()["estrategia_disponible"] is True


def test_salud_estrategia_no_disponible(client_sin_modelo: TestClient) -> None:
    assert client_sin_modelo.get("/salud").json()["estrategia_disponible"] is False


def test_openapi_tag_estrategia(client_estrategia: TestClient) -> None:
    esquema = client_estrategia.get("/openapi.json").json()
    op = esquema["paths"]["/estrategia/backtest"]["get"]
    assert op["tags"] == ["Estrategia"]
    assert "educativos" in op["description"] and "empata" in op["description"]
    assert "Estrategia" in {t["name"] for t in esquema["tags"]}
