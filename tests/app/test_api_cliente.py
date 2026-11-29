"""Pruebas del cliente HTTP de la interfaz (requests simulado, sin red)."""

from typing import Any

import pytest
import requests

from app.components import api


class RespuestaFalsa:
    """Respuesta mínima compatible con `requests.Response`."""

    def __init__(self, codigo: int, cuerpo: Any = None, json_valido: bool = True) -> None:
        self.status_code = codigo
        self._cuerpo = cuerpo
        self._json_valido = json_valido

    def json(self) -> Any:
        """Cuerpo JSON (o ValueError si no es JSON)."""
        if not self._json_valido:
            raise ValueError("no es JSON")
        return self._cuerpo


def _parchear(monkeypatch: pytest.MonkeyPatch, resultado: Any) -> list[dict[str, Any]]:
    """Sustituye `requests.request`; devuelve la lista de llamadas capturadas."""
    llamadas: list[dict[str, Any]] = []

    def _request(metodo: str, url: str, **kwargs: Any) -> Any:
        llamadas.append({"metodo": metodo, "url": url, **kwargs})
        if isinstance(resultado, Exception):
            raise resultado
        return resultado

    monkeypatch.setattr(api.requests, "request", _request)
    return llamadas


def test_get_ok_usa_api_url_y_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    llamadas = _parchear(monkeypatch, RespuestaFalsa(200, {"estado": "ok"}))
    assert api.solicitar("GET", "/salud") == {"estado": "ok"}
    assert llamadas[0]["url"] == f"{api.url_base()}/salud"
    assert llamadas[0]["timeout"] == api.TIMEOUT_GET_S


def test_post_usa_timeout_largo(monkeypatch: pytest.MonkeyPatch) -> None:
    llamadas = _parchear(monkeypatch, RespuestaFalsa(201, {"id": "x"}))
    assert api.simular(1000, 3, "SPY") == {"id": "x"}
    assert llamadas[0]["timeout"] == api.TIMEOUT_POST_S
    assert llamadas[0]["json"] == {"monto": 1000.0, "plazo_anios": 3.0, "instrumento": "SPY"}


def test_sin_conexion_mensaje_amable(monkeypatch: pytest.MonkeyPatch) -> None:
    _parchear(monkeypatch, requests.ConnectionError("rechazada"))
    with pytest.raises(api.ErrorAPI) as e:
        api.solicitar("GET", "/salud")
    assert e.value.mensaje == api.MENSAJE_SIN_CONEXION
    assert "Traceback" not in e.value.mensaje


def test_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    _parchear(monkeypatch, requests.Timeout())
    with pytest.raises(api.ErrorAPI, match="tardó demasiado"):
        api.solicitar("GET", "/instrumentos")


def test_error_404_con_detalle(monkeypatch: pytest.MonkeyPatch) -> None:
    _parchear(monkeypatch, RespuestaFalsa(404, {"detail": "No existe la simulación 1."}))
    with pytest.raises(api.ErrorAPI) as e:
        api.solicitar("GET", "/simulaciones/1")
    assert e.value.codigo == 404 and "No existe" in e.value.mensaje


def test_error_422_lista_de_errores(monkeypatch: pytest.MonkeyPatch) -> None:
    cuerpo = {"detail": [{"msg": "monto debe ser > 0"}, {"msg": "plazo inválido"}]}
    _parchear(monkeypatch, RespuestaFalsa(422, cuerpo))
    with pytest.raises(api.ErrorAPI) as e:
        api.solicitar("POST", "/simulaciones", json={})
    assert e.value.mensaje == "monto debe ser > 0; plazo inválido"


def test_respuesta_no_json(monkeypatch: pytest.MonkeyPatch) -> None:
    _parchear(monkeypatch, RespuestaFalsa(200, json_valido=False))
    with pytest.raises(api.ErrorAPI, match="no válida"):
        api.solicitar("GET", "/salud")


def test_lecturas_en_cache(api_falsa) -> None:  # noqa: ANN001 - fixture
    api.instrumentos()
    api.instrumentos()
    assert api_falsa.llamadas.count(("GET", "/instrumentos")) == 1
    api.mercado(2010)
    api.mercado(2012)  # otro parámetro → otra entrada de caché
    assert api_falsa.llamadas.count(("GET", "/mercado/resumen")) == 2


def test_simular_no_se_cachea(api_falsa) -> None:  # noqa: ANN001 - fixture
    a = api.simular(1000, 2, "SPY")
    b = api.simular(1000, 2, "SPY")
    assert a["id"] != b["id"]
    assert api_falsa.llamadas.count(("POST", "/simulaciones")) == 2


def test_horizontes_404_solo_largo(api_falsa) -> None:  # noqa: ANN001 - fixture
    hs = {h["clave"]: h for h in api.horizontes()}
    assert list(hs) == ["largo_12m", "corto_3m", "corto_1m"]
    assert hs["largo_12m"]["disponible"]
    assert not hs["corto_3m"]["disponible"] and not hs["corto_1m"]["disponible"]
    assert hs["corto_3m"]["motivo"]


def test_horizontes_503_y_sin_conexion(monkeypatch: pytest.MonkeyPatch) -> None:
    _parchear(monkeypatch, RespuestaFalsa(503, {"detail": "Modelos no cargados."}))
    assert [h["disponible"] for h in api.horizontes()] == [True, False, False]
    api.horizontes.clear()
    _parchear(monkeypatch, requests.ConnectionError("rechazada"))
    assert [h["disponible"] for h in api.horizontes()] == [True, False, False]


def test_horizontes_disponibles_y_en_cache(api_falsa) -> None:  # noqa: ANN001 - fixture
    api_falsa.horizontes_disponibles = {"largo_12m", "corto_3m"}
    hs = {h["clave"]: h for h in api.horizontes()}
    api.horizontes()
    assert hs["corto_3m"]["disponible"] and hs["corto_3m"]["motivo"] is None
    assert not hs["corto_1m"]["disponible"]
    assert hs["corto_3m"]["etiqueta"] == "Corto plazo · 3 meses"  # etiqueta de la interfaz
    assert api_falsa.llamadas.count(("GET", "/simulaciones/horizontes")) == 1


def test_simular_envia_horizonte_solo_en_corto(api_falsa) -> None:  # noqa: ANN001 - fixture
    api_falsa.horizontes_disponibles = {"largo_12m", "corto_1m"}
    api.simular(1000, 5, "SPY")
    sim = api.simular(1000, 5, "SPY", "corto_1m")
    assert "horizonte" not in api_falsa.cuerpos_simulacion[0]
    assert api_falsa.cuerpos_simulacion[1]["horizonte"] == "corto_1m"
    assert sim["plazo_meses"] == 1


def test_simular_corto_no_disponible_lanza_503(api_falsa) -> None:  # noqa: ANN001 - fixture
    with pytest.raises(api.ErrorAPI) as e:
        api.simular(1000, 5, "SPY", "corto_3m")
    assert e.value.codigo == 503
