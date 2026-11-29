from fastapi.testclient import TestClient

from api.main import app

client = TestClient(app)


def test_salud_responde_ok() -> None:
    respuesta = client.get("/salud")
    assert respuesta.status_code == 200
    datos = respuesta.json()
    assert datos["estado"] == "ok"
    # Sin lifespan no hay modelo cargado; la BD puede estar o no, pero nunca falla.
    assert {"modelo_cargado", "version_modelo", "bd_conectada"} <= set(datos)
