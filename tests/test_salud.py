from fastapi.testclient import TestClient

from api.main import app

client = TestClient(app)


def test_salud_responde_ok() -> None:
    respuesta = client.get("/salud")
    assert respuesta.status_code == 200
    assert respuesta.json()["estado"] == "ok"
