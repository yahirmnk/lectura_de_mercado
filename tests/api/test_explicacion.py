"""Pruebas de POST /explicacion (plantilla y LLM mockeado; nunca usa la red)."""

import uuid
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient

import api.main as api_main
import api.services.explicacion as servicio
from api.schemas.comun import AVISO
from core.config import Settings, get_settings


class ClienteFalso:
    """Imita `anthropic.Anthropic` y registra los argumentos de la llamada."""

    def __init__(self, texto: str = "Explicación de prueba.", falla: bool = False) -> None:
        self.llamadas: list[dict[str, Any]] = []
        self._texto, self._falla = texto, falla
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kwargs: Any) -> SimpleNamespace:
        self.llamadas.append(kwargs)
        if self._falla:
            raise TimeoutError("sin red")
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=self._texto)])


@pytest.fixture
def sim_id(client: TestClient) -> str:
    r = client.post("/simulaciones", json={"monto": 10000, "plazo_anios": 3, "instrumento": "SPY"})
    return r.json()["id"]


@pytest.fixture(autouse=True)
def sin_red(monkeypatch: pytest.MonkeyPatch) -> None:
    """Cualquier intento de crear el cliente real falla la prueba."""

    def _prohibido(settings: Settings) -> None:
        raise AssertionError("No se debe crear el cliente real de anthropic en pruebas")

    monkeypatch.setattr(servicio, "_crear_cliente", _prohibido)


def _con_llave(settings_api: Settings) -> Settings:
    con_llave = settings_api.model_copy(update={"anthropic_api_key": "sk-prueba"})
    api_main.app.dependency_overrides[get_settings] = lambda: con_llave
    return con_llave


def test_plantilla_sin_llave(client: TestClient, sim_id: str) -> None:
    r = client.post("/explicacion", json={"simulacion_id": sim_id})
    assert r.status_code == 200
    d = r.json()
    assert d["fuente"] == "plantilla" and d["modelo_llm"] is None
    assert "P50" in d["texto"] and "USD" in d["texto"]
    assert AVISO in d["texto"]


def test_plantilla_con_resultado_en_cuerpo(client: TestClient) -> None:
    resultado = {
        "instrumento": "CETES28",
        "monto": 1000,
        "plazo_anios": 1,
        "p10": 1064,
        "p50": 1064,
        "p90": 1064,
        "prob_perdida": 0.0,
        "rendimiento_anualizado_p50": 0.064,
    }
    r = client.post("/explicacion", json={"resultado": resultado})
    assert r.status_code == 200
    assert "MXN" in r.json()["texto"] and "1 año" in r.json()["texto"]


def test_llm_mockeado(
    client: TestClient, sim_id: str, settings_api: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    con_llave = _con_llave(settings_api)
    falso = ClienteFalso("El escenario central es de unos 12,900 USD.")
    monkeypatch.setattr(servicio, "_crear_cliente", lambda s: falso)
    r = client.post("/explicacion", json={"simulacion_id": sim_id})
    assert r.status_code == 200
    d = r.json()
    assert d["fuente"] == "llm" and d["modelo_llm"] == con_llave.llm_model
    assert d["texto"].startswith("El escenario central")
    assert AVISO in d["texto"]  # se agrega si el LLM lo omite
    llamada = falso.llamadas[0]
    assert llamada["model"] == con_llave.llm_model
    assert llamada["max_tokens"] == con_llave.llm_max_tokens
    assert "no recomiendes comprar" in llamada["system"]
    assert "p50" in llamada["messages"][0]["content"]
    assert "muestras" not in llamada["messages"][0]["content"]


def test_llm_falla_cae_a_plantilla(
    client: TestClient, sim_id: str, settings_api: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    _con_llave(settings_api)
    monkeypatch.setattr(servicio, "_crear_cliente", lambda s: ClienteFalso(falla=True))
    r = client.post("/explicacion", json={"simulacion_id": sim_id})
    assert r.status_code == 200 and r.json()["fuente"] == "plantilla"


def test_explicacion_404_y_422(client: TestClient) -> None:
    assert client.post("/explicacion", json={"simulacion_id": str(uuid.uuid4())}).status_code == 404
    assert client.post("/explicacion", json={}).status_code == 422
    assert client.post("/explicacion", json={"resultado": {"monto": 1}}).status_code == 422
