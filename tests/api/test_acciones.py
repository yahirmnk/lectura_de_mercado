"""Pruebas de la API con acciones individuales (MSFT, NVDA, WALMEX.MX), con contextos falsos."""

import uuid
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

import api.services.explicacion as servicio
from api.models import Instrumento, Modelo, Simulacion
from api.services.seed import sembrar
from api.services.simulaciones import MENSAJE_ACCION_SOLO_LARGO
from core.config import Settings
from tests.api.test_explicacion import ClienteFalso, _con_llave

BODY_NVDA = {"monto": 10000, "plazo_anios": 3, "instrumento": "NVDA"}


@pytest.fixture(autouse=True)
def sin_red(monkeypatch: pytest.MonkeyPatch) -> None:
    """Cualquier intento de crear el cliente real de Gemini falla la prueba."""

    def _prohibido(settings: Settings) -> None:
        raise AssertionError("No se debe crear el cliente real de Gemini en pruebas")

    monkeypatch.setattr(servicio, "_crear_cliente", _prohibido)


def test_catalogo_con_acciones(client_con_acciones: TestClient) -> None:
    r = client_con_acciones.get("/instrumentos")
    assert r.status_code == 200
    datos = r.json()
    assert datos["version_kmeans"] == "acciones-v1-prod"
    assert datos["k"] == 3
    por_clave = {i["clave"]: i for i in datos["instrumentos"]}
    assert len(por_clave) == 9
    nvda = por_clave["NVDA"]
    assert nvda["tipo"] == "accion" and nvda["moneda"] == "USD"
    assert nvda["disponible"] is True and nvda["horizontes"] == ["largo_12m"]
    assert "sesgo de supervivencia" in nvda["nota_sesgo"]
    assert nvda["perfil_riesgo"] == "agresivo"
    assert nvda["pct_ventanas_agresivo"] == pytest.approx(0.63)
    assert nvda["indice_referencia"] is None
    assert por_clave["WALMEX.MX"]["moneda"] == "MXN"
    # El K-Means nuevo se usa para TODOS los instrumentos.
    assert por_clave["SPY"]["perfil_riesgo"] == "moderado-conservador"
    assert por_clave["SPY"]["nota_sesgo"] is None and por_clave["SPY"]["tipo"] == "etf"
    cetes = por_clave["CETES28"]
    assert cetes["tipo"] == "bancario" and cetes["moneda"] == "MXN"
    assert set(cetes["horizontes"]) == {"largo_12m", "corto_3m", "corto_1m"}


def test_simulacion_accion_201_con_nota_sesgo(
    client_con_acciones: TestClient, sesiones: sessionmaker[Session]
) -> None:
    r = client_con_acciones.post("/simulaciones", json={**BODY_NVDA, "instrumento": "nvda"})
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["instrumento"] == "NVDA" and d["indice"] is None
    assert d["tipo"] == "accion" and d["moneda"] == "USD"
    assert d["alternativa_anio1"] == "baseline"
    assert "sesgo de supervivencia" in d["nota_sesgo"]
    assert d["version_modelo"] == "acciones-v1-prod"
    assert d["horizonte"] == "largo_12m" and d["plazo_meses"] == 36
    assert d["p10"] < d["p50"] < d["p90"]
    assert set(d["cuantiles_anio1_simple"]) == {"q10", "q50", "q90"}

    with sesiones() as db:
        sim = db.get(Simulacion, uuid.UUID(d["id"]))
        assert sim is not None and sim.instrumento.clave == "NVDA"
        for k in ("nota_sesgo", "tipo", "moneda", "alternativa_anio1"):
            assert sim.resultado[k] == d[k]

    g = client_con_acciones.get(f"/simulaciones/{d['id']}")
    assert g.status_code == 200
    for k in ("nota_sesgo", "tipo", "moneda", "alternativa_anio1", "p50"):
        assert g.json()[k] == d[k]


def test_walmex_en_mxn(client_con_acciones: TestClient) -> None:
    r = client_con_acciones.post(
        "/simulaciones", json={"monto": 10000, "plazo_anios": 2, "instrumento": "walmex.mx"}
    )
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["instrumento"] == "WALMEX.MX"
    assert d["moneda"] == "MXN" and d["alternativa_anio1"] == "modelo"
    assert "pesos mexicanos (MXN)" in d["nota_moneda"]
    assert d["nota_sesgo"]


def test_no_acciones_traen_campos_nuevos_en_none(client_con_acciones: TestClient) -> None:
    spy = client_con_acciones.post(
        "/simulaciones", json={"monto": 10000, "plazo_anios": 3, "instrumento": "SPY"}
    ).json()
    assert spy["nota_sesgo"] is None and spy["alternativa_anio1"] is None
    assert spy["tipo"] == "etf" and spy["moneda"] == "USD"
    cetes = client_con_acciones.post(
        "/simulaciones", json={"monto": 10000, "plazo_anios": 3, "instrumento": "CETES28"}
    ).json()
    assert cetes["tipo"] == "bancario" and cetes["moneda"] == "MXN"
    assert cetes["nota_sesgo"] is None


@pytest.mark.parametrize("horizonte", ["corto_3m", "corto_1m"])
def test_accion_con_horizonte_corto_503(client_con_acciones: TestClient, horizonte: str) -> None:
    r = client_con_acciones.post(
        "/simulaciones", json={"monto": 10000, "instrumento": "MSFT", "horizonte": horizonte}
    )
    assert r.status_code == 503
    assert r.json()["detail"] == MENSAJE_ACCION_SOLO_LARGO


def test_accion_no_disponible_503(client: TestClient) -> None:
    r = client.post("/simulaciones", json=BODY_NVDA)
    assert r.status_code == 503
    detalle = r.json()["detail"]
    assert "NVDA" in detalle and "no está disponible" in detalle
    # Con horizonte corto el mensaje es el propio de acciones (aunque no haya artefactos).
    r2 = client.post(
        "/simulaciones", json={"monto": 10000, "instrumento": "NVDA", "horizonte": "corto_1m"}
    )
    assert r2.status_code == 503 and r2.json()["detail"] == MENSAJE_ACCION_SOLO_LARGO


def test_instrumento_invalido_sigue_422(client_con_acciones: TestClient) -> None:
    r = client_con_acciones.post("/simulaciones", json={**BODY_NVDA, "instrumento": "AAPL"})
    assert r.status_code == 422
    assert "WALMEX.MX" in r.text


def test_salud_acciones_disponibles(client_con_acciones: TestClient) -> None:
    assert client_con_acciones.get("/salud").json()["acciones_disponibles"] is True


def test_salud_sin_modelo_sin_acciones(client_sin_modelo: TestClient) -> None:
    assert client_sin_modelo.get("/salud").json()["acciones_disponibles"] is False


def test_salud_sin_acciones(client: TestClient) -> None:
    assert client.get("/salud").json()["acciones_disponibles"] is False


def test_metricas_con_secciones_de_acciones(client_con_acciones: TestClient) -> None:
    d = client_con_acciones.get("/modelo/metricas").json()
    # Los campos existentes no cambian.
    assert d["version_produccion"] == "v2" and d["kmeans"]["k_elegido"] == 3
    acc = d["acciones"]
    assert acc["version_evaluada"] == "acciones-v1"
    assert acc["alternativa_por_accion"]["NVDA"] == "baseline"
    assert set(acc["metricas_validacion"]["MSFT"]) == {"baseline", "modelo", "referencia_indices"}
    assert acc["metricas_test"]["WALMEX.MX"]["alternativa_elegida"] == "modelo"
    assert acc["resumen_test"]["MSFT"]["elegida_supera_baseline"] is True
    assert acc["resumen_test"]["WALMEX.MX"]["elegida_supera_baseline"] is False
    assert acc["perdieron_en_test"] == ["WALMEX.MX"]
    assert "WALMEX.MX" in acc["nota_perdida_test"]
    assert "PIERDE" in acc["conclusion"]
    assert "supervivencia" in acc["nota_sesgo"]
    km = d["kmeans_acciones"]
    assert km["k_elegido"] == 3 and km["k_optimo_metricas"] == 6
    assert km["k_fijado_por_interpretabilidad"] is True and km["k_silueta_maxima"] == 3
    assert "interpretabilidad" in km["advertencia"] and "k = 6" in km["advertencia"]
    assert "conservan la etiqueta" in km["advertencia"]
    assert {"silueta", "davies_bouldin", "inercia"} <= set(km["metricas_por_k"][0])
    assert any(p["instrumento"] == "NVDA" for p in km["perfiles"])
    assert km["instrumentos_que_cambian_etiqueta"] == []


def test_metricas_sin_acciones_secciones_none(client: TestClient) -> None:
    d = client.get("/modelo/metricas").json()
    assert d["acciones"] is None and d["kmeans_acciones"] is None


def test_seed_idempotente_con_acciones(
    client_con_acciones: TestClient, settings_api: Settings, sesiones: sessionmaker[Session]
) -> None:
    # El cliente ya sembró al arrancar; se siembra dos veces más.
    with sesiones() as db:
        sembrar(db, settings_api)
        sembrar(db, settings_api)
        assert db.scalar(select(func.count()).select_from(Instrumento)) == 9
        walmex = db.scalar(select(Instrumento).where(Instrumento.clave == "WALMEX.MX"))
        assert walmex is not None
        assert walmex.tipo == "accion" and walmex.moneda == "MXN"
        assert walmex.indice_referencia is None
        nvda = db.scalar(select(Instrumento).where(Instrumento.clave == "NVDA"))
        assert nvda is not None and nvda.perfil_riesgo == "agresivo"
        modelos = {m.version: m for m in db.scalars(select(Modelo))}
        assert {"acciones-v1", "acciones-v1-prod"} <= set(modelos)
        assert modelos["acciones-v1"].tipo == "evaluado" and not modelos["acciones-v1"].activo
        assert modelos["acciones-v1-prod"].tipo == "produccion"
        assert modelos["acciones-v1-prod"].activo
        assert modelos["acciones-v1"].metricas["fuente"] == "acciones-v1"
        assert db.scalar(select(func.count()).select_from(Modelo)) == 2


def test_explicacion_plantilla_accion(client_con_acciones: TestClient) -> None:
    sim = client_con_acciones.post(
        "/simulaciones", json={"monto": 10000, "plazo_anios": 2, "instrumento": "WALMEX.MX"}
    ).json()
    r = client_con_acciones.post("/explicacion", json={"simulacion_id": sim["id"]})
    assert r.status_code == 200
    texto = r.json()["texto"]
    assert r.json()["fuente"] == "plantilla"
    assert "10,000.00 MXN" in texto and "USD" not in texto
    assert "sesgo de supervivencia" in texto.lower()


def test_explicacion_plantilla_accion_desde_cuerpo_sin_nota() -> None:
    resultado: dict[str, Any] = {
        "instrumento": "NVDA",
        "monto": 10000,
        "plazo_anios": 3,
        "p10": 7000.0,
        "p50": 26000.0,
        "p90": 90000.0,
        "prob_perdida": 0.17,
    }
    s = Settings(_env_file=None)
    texto = servicio.explicacion_plantilla(resultado, s)
    assert "USD" in texto and "sesgo de supervivencia" in texto.lower()
    datos = servicio.datos_para_llm(resultado, s)
    assert datos["tipo"] == "accion" and datos["moneda"] == "USD" and datos["nota_sesgo"]
    spy = servicio.datos_para_llm({**resultado, "instrumento": "SPY"}, s)
    assert "nota_sesgo" not in spy


def test_explicacion_llm_accion_sin_ids_ni_alias(
    client_con_acciones: TestClient, settings_api: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    _con_llave(settings_api)
    sim = client_con_acciones.post(
        "/simulaciones",
        json={
            "monto": 10000,
            "plazo_anios": 2,
            "instrumento": "WALMEX.MX",
            "alias": "alias_secreto",
        },
    ).json()
    falso = ClienteFalso()
    monkeypatch.setattr(servicio, "_crear_cliente", lambda s: falso)
    r = client_con_acciones.post("/explicacion", json={"simulacion_id": sim["id"]})
    assert r.status_code == 200 and r.json()["fuente"] == "llm"
    enviado = falso.llamadas[0]["contents"]
    assert '"moneda": "MXN"' in enviado
    assert '"tipo": "accion"' in enviado and "nota_sesgo" in enviado
    assert "alias_secreto" not in enviado and sim["id"] not in enviado
    assert sim["usuario_id"] not in enviado and "usuario" not in enviado
    assert "sesgo de supervivencia" in falso.llamadas[0]["config"].system_instruction
