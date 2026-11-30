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
    """Imita `google.genai.Client` y registra los argumentos de la llamada."""

    def __init__(
        self, texto: str = "Explicación de prueba.", falla: bool = False, fin: str = "STOP"
    ) -> None:
        self.llamadas: list[dict[str, Any]] = []
        self._texto, self._falla, self._fin = texto, falla, fin
        self.models = SimpleNamespace(generate_content=self._generate)

    def _generate(self, **kwargs: Any) -> SimpleNamespace:
        self.llamadas.append(kwargs)
        if self._falla:
            raise TimeoutError("sin red / límite de cuota")
        return SimpleNamespace(
            text=self._texto, candidates=[SimpleNamespace(finish_reason=self._fin)]
        )


@pytest.fixture
def sim_id(client: TestClient) -> str:
    r = client.post("/simulaciones", json={"monto": 10000, "plazo_anios": 3, "instrumento": "SPY"})
    return r.json()["id"]


@pytest.fixture(autouse=True)
def sin_red(monkeypatch: pytest.MonkeyPatch) -> None:
    """Cualquier intento de crear el cliente real falla la prueba."""

    def _prohibido(settings: Settings) -> None:
        raise AssertionError("No se debe crear el cliente real de Gemini en pruebas")

    monkeypatch.setattr(servicio, "_crear_cliente", _prohibido)


def _con_llave(settings_api: Settings) -> Settings:
    con_llave = settings_api.model_copy(update={"gemini_api_key": "clave-de-prueba"})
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
    assert d["fuente"] == "llm" and d["modelo_llm"] == con_llave.gemini_model
    assert d["texto"].startswith("El escenario central")
    assert AVISO in d["texto"]  # se agrega si el LLM lo omite
    llamada = falso.llamadas[0]
    assert llamada["model"] == con_llave.gemini_model
    assert llamada["config"].max_output_tokens == con_llave.llm_max_tokens
    assert "no recomiendes comprar" in llamada["config"].system_instruction
    assert "p50" in llamada["contents"]
    assert "muestras" not in llamada["contents"]


def test_llm_no_recibe_datos_personales(
    client: TestClient, settings_api: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    _con_llave(settings_api)
    r = client.post(
        "/simulaciones",
        json={"monto": 10000, "plazo_anios": 3, "instrumento": "SPY", "alias": "alias_secreto"},
    )
    sim = r.json()
    falso = ClienteFalso()
    monkeypatch.setattr(servicio, "_crear_cliente", lambda s: falso)
    assert client.post("/explicacion", json={"simulacion_id": sim["id"]}).status_code == 200
    enviado = falso.llamadas[0]["contents"]
    assert "alias_secreto" not in enviado
    assert sim["id"] not in enviado
    if sim.get("usuario_id"):
        assert sim["usuario_id"] not in enviado
    assert "usuario" not in enviado


def test_llm_principal_falla_usa_respaldo(
    client: TestClient, sim_id: str, settings_api: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    con_llave = _con_llave(settings_api)
    principal, respaldo = con_llave.gemini_model, con_llave.gemini_modelos_respaldo[0]

    class FallaSoloPrincipal(ClienteFalso):
        def _generate(self, **kwargs: Any) -> SimpleNamespace:
            if kwargs["model"] == principal:
                self.llamadas.append(kwargs)
                raise TimeoutError("503 saturado")
            return super()._generate(**kwargs)

    falso = FallaSoloPrincipal("Texto del respaldo.")
    monkeypatch.setattr(servicio, "_crear_cliente", lambda s: falso)
    d = client.post("/explicacion", json={"simulacion_id": sim_id}).json()
    assert d["fuente"] == "llm" and d["modelo_llm"] == respaldo
    assert [c["model"] for c in falso.llamadas] == [principal, respaldo]


def test_llm_respuesta_truncada_cae_a_plantilla(
    client: TestClient, sim_id: str, settings_api: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    _con_llave(settings_api)
    cortado = ClienteFalso("En el escenario central o mediana", fin="FinishReason.MAX_TOKENS")
    monkeypatch.setattr(servicio, "_crear_cliente", lambda s: cortado)
    d = client.post("/explicacion", json={"simulacion_id": sim_id}).json()
    assert d["fuente"] == "plantilla"
    assert not d["texto"].startswith("En el escenario central o mediana")


def test_llm_respuesta_vacia_cae_a_plantilla(
    client: TestClient, sim_id: str, settings_api: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    _con_llave(settings_api)
    monkeypatch.setattr(servicio, "_crear_cliente", lambda s: ClienteFalso(texto=""))
    r = client.post("/explicacion", json={"simulacion_id": sim_id})
    assert r.status_code == 200 and r.json()["fuente"] == "plantilla"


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


def test_plantilla_horizonte_corto_en_meses() -> None:
    resultado = {
        "instrumento": "SPY",
        "monto": 10000,
        "plazo_anios": 0.25,
        "horizonte": "corto_3m",
        "plazo_meses": 3,
        "p10": 9400.0,
        "p50": 10150.0,
        "p90": 10800.0,
        "prob_perdida": 0.4,
        "rendimiento_anualizado_p50": 0.06,
    }
    texto = servicio.explicacion_plantilla(resultado, Settings(_env_file=None))
    assert "durante 3 meses" in texto and "0.25" not in texto
    datos = servicio.datos_para_llm(resultado, Settings(_env_file=None))
    assert datos["horizonte"] == "corto_3m" and datos["plazo_meses"] == 3


# --- Idioma (es | en) ---


def test_plantilla_en_ingles(client: TestClient, sim_id: str) -> None:
    from api.schemas.comun import AVISO_EN

    r = client.post("/explicacion", json={"simulacion_id": sim_id, "idioma": "en"})
    assert r.status_code == 200
    d = r.json()
    assert d["idioma"] == "en" and d["aviso"] == AVISO_EN
    assert d["texto"].startswith("If you invest") and "3 years" in d["texto"]
    assert "dividends" in d["texto"]  # nota de moneda traducida
    assert AVISO_EN in d["texto"] and AVISO not in d["texto"]
    assert "escenario" not in d["texto"]


def test_idioma_por_defecto_es_y_invalido_422(client: TestClient, sim_id: str) -> None:
    d = client.post("/explicacion", json={"simulacion_id": sim_id}).json()
    assert d["idioma"] == "es" and d["aviso"] == AVISO
    r = client.post("/explicacion", json={"simulacion_id": sim_id, "idioma": "fr"})
    assert r.status_code == 422


def test_plantilla_en_ingles_accion_y_corto() -> None:
    resultado = {
        "instrumento": "NVDA",
        "tipo": "accion",
        "monto": 1000,
        "plazo_anios": 0.25,
        "horizonte": "corto_3m",
        "plazo_meses": 3,
        "p10": 900,
        "p50": 1020,
        "p90": 1150,
        "prob_perdida": 0.4,
    }
    texto = servicio.explicacion_plantilla(resultado, Settings(_env_file=None), "en")
    assert "3 months" in texto and "Survivorship bias." in texto
    assert "sesgo" not in texto.lower()


def test_llm_en_ingles_usa_prompt_en(
    client: TestClient, sim_id: str, settings_api: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    from api.schemas.comun import AVISO_EN

    _con_llave(settings_api)
    falso = ClienteFalso("The central scenario is about 12,900 USD.")
    monkeypatch.setattr(servicio, "_crear_cliente", lambda s: falso)
    d = client.post("/explicacion", json={"simulacion_id": sim_id, "idioma": "en"}).json()
    assert d["fuente"] == "llm" and d["texto"].endswith(AVISO_EN)
    llamada = falso.llamadas[0]
    assert "plain and simple English" in llamada["config"].system_instruction
    assert llamada["contents"].startswith("Explain this simulation result")
