"""Pruebas de POST/GET /simulaciones (persistencia, validación y 404)."""

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from api.models import Prediccion, Simulacion, Usuario
from api.schemas.comun import AVISO

BODY = {"monto": 10000, "plazo_anios": 3, "instrumento": "SPY"}


def test_post_simulacion_y_persistencia(
    client: TestClient, sesiones: sessionmaker[Session]
) -> None:
    r = client.post("/simulaciones", json=BODY)
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["instrumento"] == "SPY" and d["indice"] == "^GSPC"
    assert d["p10"] < d["p50"] < d["p90"]
    assert 0 < d["prob_perdida"] < 1
    assert d["version_modelo"] == "v2"
    assert "dólares" in d["nota_moneda"]
    assert d["aviso"] == AVISO
    assert d["trayectorias"]["t"] == [0.0, 1.0, 2.0, 3.0]
    assert len(d["trayectorias"]["p50"]) == 4

    with sesiones() as db:
        sim = db.get(Simulacion, uuid.UUID(d["id"]))
        assert sim is not None
        assert float(sim.monto) == 10000
        assert sim.instrumento.clave == "SPY"
        pred = db.scalar(select(Prediccion).where(Prediccion.simulacion_id == sim.id))
        assert pred is not None and pred.p50 == pytest.approx(d["p50"])

    g = client.get(f"/simulaciones/{d['id']}")
    assert g.status_code == 200
    assert g.json()["p50"] == pytest.approx(d["p50"])
    assert g.json()["trayectorias"] == d["trayectorias"]


def test_post_cetes(client: TestClient) -> None:
    r = client.post(
        "/simulaciones", json={"monto": 5000, "plazo_anios": 2, "instrumento": "cetes28"}
    )
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["instrumento"] == "CETES28"
    assert d["prob_perdida"] == 0.0
    assert d["tasa_anual_pct"] == 6.2
    assert "MXN" in d["nota_moneda"]


def test_alias_crea_usuario_anonimo(client: TestClient, sesiones: sessionmaker[Session]) -> None:
    r = client.post("/simulaciones", json={**BODY, "alias": "inv-01"})
    assert r.status_code == 201
    uid = r.json()["usuario_id"]
    assert uid is not None
    r2 = client.post("/simulaciones", json={**BODY, "usuario_id": uid})
    assert r2.status_code == 201 and r2.json()["usuario_id"] == uid
    with sesiones() as db:
        assert db.scalar(select(func.count()).select_from(Usuario)) == 1


def test_usuario_inexistente_404(client: TestClient) -> None:
    r = client.post("/simulaciones", json={**BODY, "usuario_id": str(uuid.uuid4())})
    assert r.status_code == 404


@pytest.mark.parametrize(
    "cambio",
    [
        {"monto": 0},
        {"monto": -5},
        {"monto": 1e12},
        {"plazo_anios": 0},
        {"plazo_anios": 31},
        {"instrumento": "BTC"},
        {"alias": "Juan Pérez"},
    ],
)
def test_validacion_422(client: TestClient, cambio: dict) -> None:
    r = client.post("/simulaciones", json={**BODY, **cambio})
    assert r.status_code == 422


def test_instrumento_invalido_mensaje_claro(client: TestClient) -> None:
    r = client.post("/simulaciones", json={**BODY, "instrumento": "BTC"})
    assert "no disponible" in r.text and "SPY" in r.text


def test_get_simulacion_inexistente_404(client: TestClient) -> None:
    r = client.get(f"/simulaciones/{uuid.uuid4()}")
    assert r.status_code == 404
    assert "No existe la simulación" in r.json()["detail"]


def test_get_id_invalido_422(client: TestClient) -> None:
    assert client.get("/simulaciones/no-es-uuid").status_code == 422
