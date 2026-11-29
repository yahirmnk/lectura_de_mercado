"""Pruebas del parámetro `horizonte` de /simulaciones, GET /simulaciones/horizontes y /salud."""

import typing
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

import api.main as api_main
from api.models import Simulacion
from api.schemas.simulaciones import Horizonte
from api.services.horizontes import ETIQUETAS, MENSAJE_CORTO_NO_DISPONIBLE
from api.services.simulaciones import a_respuesta
from ml.montecarlo import HORIZONTES

BODY = {"monto": 10000, "plazo_anios": 3, "instrumento": "SPY"}


def test_literal_coincide_con_montecarlo() -> None:
    assert set(typing.get_args(Horizonte)) == set(HORIZONTES) == set(ETIQUETAS)


def test_default_largo_igual_que_antes(client: TestClient) -> None:
    sin = client.post("/simulaciones", json=BODY)
    con = client.post("/simulaciones", json={**BODY, "horizonte": "largo_12m"})
    assert sin.status_code == con.status_code == 201
    a, b = sin.json(), con.json()
    assert a["horizonte"] == "largo_12m"
    assert a["plazo_anios"] == 3 and a["plazo_meses"] == 36
    assert a["cuantiles_horizonte_simple"] is None and a["cuantiles_base_simple"] is None
    for k in ("p10", "p50", "p90", "prob_perdida", "trayectorias", "supuestos"):
        assert a[k] == b[k]


def test_largo_fraccionario_plazo_meses(client: TestClient) -> None:
    d = client.post("/simulaciones", json={**BODY, "plazo_anios": 2.5}).json()
    assert d["plazo_meses"] == pytest.approx(30)


@pytest.mark.parametrize(("horizonte", "meses"), [("corto_3m", 3), ("corto_1m", 1)])
def test_corto_disponible(
    client_con_cortos: TestClient,
    sesiones: sessionmaker[Session],
    horizonte: str,
    meses: int,
) -> None:
    r = client_con_cortos.post(
        "/simulaciones", json={"monto": 10000, "instrumento": "QQQ", "horizonte": horizonte}
    )
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["horizonte"] == horizonte
    assert d["plazo_meses"] == meses
    assert d["plazo_anios"] == pytest.approx(meses / 12)
    assert d["indice"] == "^IXIC"
    assert d["version_modelo"] == "corto-v1-prod"
    assert d["p10"] < d["p50"] < d["p90"]
    assert set(d["cuantiles_horizonte_simple"]) == {"q10", "q50", "q90"}
    assert set(d["cuantiles_base_simple"]) == {"q10", "q50", "q90"}
    assert d["trayectorias"]["t"][-1] == pytest.approx(meses / 12)

    with sesiones() as db:
        sim = db.get(Simulacion, uuid.UUID(d["id"]))
        assert sim is not None
        assert sim.horizonte == horizonte
        assert sim.plazo_anios == pytest.approx(meses / 12)
        assert sim.resultado["horizonte"] == horizonte

    g = client_con_cortos.get(f"/simulaciones/{d['id']}")
    assert g.status_code == 200
    assert g.json()["horizonte"] == horizonte
    assert g.json()["plazo_meses"] == meses
    assert g.json()["cuantiles_horizonte_simple"] == d["cuantiles_horizonte_simple"]


def test_corto_ignora_plazo_anios(client_con_cortos: TestClient) -> None:
    r = client_con_cortos.post(
        "/simulaciones", json={**BODY, "plazo_anios": 99, "horizonte": "corto_1m"}
    )
    assert r.status_code == 201, r.text
    assert r.json()["plazo_meses"] == 1


def test_corto_no_disponible_503(client: TestClient) -> None:
    r = client.post("/simulaciones", json={**BODY, "horizonte": "corto_3m"})
    assert r.status_code == 503
    assert r.json()["detail"] == MENSAJE_CORTO_NO_DISPONIBLE
    assert "aún no está disponible" in r.json()["detail"]


def test_cetes_corto_sin_modelos_cortos(client: TestClient) -> None:
    r = client.post(
        "/simulaciones", json={"monto": 5000, "instrumento": "CETES28", "horizonte": "corto_1m"}
    )
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["horizonte"] == "corto_1m" and d["plazo_meses"] == 1
    assert d["prob_perdida"] == 0.0


@pytest.mark.parametrize(
    "cambio",
    [
        {"horizonte": "corto_6m"},
        {"horizonte": ""},
        {"horizonte": None},
        {"plazo_anios": None},
        {"plazo_anios": 0.5},
        {"plazo_anios": 31},
    ],
)
def test_validacion_horizonte_422(client: TestClient, cambio: dict) -> None:
    r = client.post("/simulaciones", json={**BODY, **cambio})
    assert r.status_code == 422, r.text


def test_largo_sin_plazo_mensaje_claro(client: TestClient) -> None:
    r = client.post("/simulaciones", json={"monto": 10000, "instrumento": "SPY"})
    assert r.status_code == 422
    assert "plazo_anios" in r.text and "obligatorio" in r.text


def test_horizontes_sin_cortos(client: TestClient) -> None:
    api_main.app.state.modelos.contexto.error_corto = "FileNotFoundError: corto-v1-prod"
    r = client.get("/simulaciones/horizontes")
    assert r.status_code == 200
    d = r.json()
    assert d["por_defecto"] == "largo_12m"
    por_clave = {h["clave"]: h for h in d["horizontes"]}
    assert list(por_clave) == ["largo_12m", "corto_3m", "corto_1m"]
    assert por_clave["largo_12m"] == {
        "clave": "largo_12m",
        "etiqueta": "Largo plazo · 12 meses",
        "meses": 12,
        "disponible": True,
        "motivo": None,
    }
    assert por_clave["corto_3m"]["etiqueta"] == "Corto plazo · 3 meses"
    assert por_clave["corto_1m"]["etiqueta"] == "Corto plazo · 1 mes"
    for clave in ("corto_3m", "corto_1m"):
        assert por_clave[clave]["disponible"] is False
        assert "aún no está disponible" in por_clave[clave]["motivo"]
        assert "corto-v1-prod" in por_clave[clave]["motivo"]


def test_horizontes_con_cortos(client_con_cortos: TestClient) -> None:
    d = client_con_cortos.get("/simulaciones/horizontes").json()
    assert all(h["disponible"] and h["motivo"] is None for h in d["horizontes"])
    assert [h["meses"] for h in d["horizontes"]] == [12, 3, 1]


def test_horizontes_sin_modelo(client_sin_modelo: TestClient) -> None:
    d = client_sin_modelo.get("/simulaciones/horizontes").json()
    assert all(not h["disponible"] and h["motivo"] for h in d["horizontes"])


def test_salud_horizontes_sin_cortos(client: TestClient) -> None:
    assert client.get("/salud").json()["horizontes_disponibles"] == ["largo_12m"]


def test_salud_horizontes_con_cortos(client_con_cortos: TestClient) -> None:
    assert client_con_cortos.get("/salud").json()["horizontes_disponibles"] == [
        "largo_12m",
        "corto_3m",
        "corto_1m",
    ]


def test_salud_horizontes_sin_modelo(client_sin_modelo: TestClient) -> None:
    assert client_sin_modelo.get("/salud").json()["horizontes_disponibles"] == []


def test_a_respuesta_fila_antigua_sin_horizonte(
    client: TestClient, sesiones: sessionmaker[Session]
) -> None:
    """Simulaciones guardadas antes de la columna (resultado sin horizonte) siguen leyéndose."""
    d = client.post("/simulaciones", json=BODY).json()
    with sesiones() as db:
        sim = db.get(Simulacion, uuid.UUID(d["id"]))
        assert sim is not None
        sim.resultado = {
            k: v for k, v in sim.resultado.items() if k not in ("horizonte", "plazo_meses")
        }
        db.commit()
        r = a_respuesta(sim)
    assert r["horizonte"] == "largo_12m" and r["plazo_meses"] == 36


def test_openapi_documenta_horizonte(client: TestClient) -> None:
    esquema = client.get("/openapi.json").json()
    assert "/simulaciones/horizontes" in esquema["paths"]
    props = esquema["components"]["schemas"]["SimulacionIn"]["properties"]
    assert set(props["horizonte"]["enum"]) == set(HORIZONTES)
    assert props["horizonte"]["default"] == "largo_12m"
    assert "corto_3m" in props["horizonte"]["examples"]
