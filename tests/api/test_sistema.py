"""Pruebas de /salud, /instrumentos, /modelo/metricas, OpenAPI y arranque sin artefactos."""

from fastapi.testclient import TestClient

from api.schemas.comun import AVISO


def test_salud_con_modelo_y_bd(client: TestClient) -> None:
    r = client.get("/salud")
    assert r.status_code == 200
    datos = r.json()
    assert datos["estado"] == "ok"
    assert datos["modelo_cargado"] is True
    assert datos["version_modelo"] == "v2"
    assert datos["bd_conectada"] is True


def test_instrumentos_desde_bd_con_perfil(client: TestClient) -> None:
    r = client.get("/instrumentos")
    assert r.status_code == 200
    datos = r.json()
    assert datos["fuente"] == "bd"
    por_clave = {i["clave"]: i for i in datos["instrumentos"]}
    assert set(por_clave) == {
        "^GSPC",
        "^IXIC",
        "SPY",
        "VOO",
        "QQQ",
        "CETES28",
        "MSFT",
        "NVDA",
        "WALMEX.MX",
    }
    # Sin artefactos de acciones: aparecen en el catálogo pero no se pueden simular.
    assert por_clave["NVDA"]["disponible"] is False and por_clave["NVDA"]["horizontes"] == []
    assert por_clave["SPY"]["disponible"] is True and por_clave["SPY"]["nota_sesgo"] is None
    # Sin K-Means de acciones se cae al de producción (v2).
    assert datos["version_kmeans"] == "v2"
    assert por_clave["CETES28"]["perfil_riesgo"] == "conservador"
    assert por_clave["CETES28"]["moneda"] == "MXN"
    assert por_clave["SPY"]["indice_referencia"] == "^GSPC"
    assert por_clave["QQQ"]["pct_ventanas_agresivo"] == 0.230


def test_metricas_modelo(client: TestClient) -> None:
    r = client.get("/modelo/metricas")
    assert r.status_code == 200
    datos = r.json()
    assert datos["version_produccion"] == "v2"
    assert datos["version_evaluada"] == "v1"
    assert "todos los datos" in datos["nota"]
    assert "NO supera al baseline en pinball media" in datos["conclusion"]
    assert "colas" in datos["conclusion"]
    assert set(datos["metricas_test"]["modelo"]) == {"global", "^GSPC", "^IXIC"}
    assert "rmse_log" in datos["metricas_test"]["baseline"]["global"]
    assert set(datos["comparacion_conjuntos"]) == {"A", "B", "C"}
    assert datos["kmeans"]["k_elegido"] == 3
    assert {"silueta", "davies_bouldin", "inercia"} <= set(datos["kmeans"]["metricas_por_k"][0])
    assert datos["shap_top"][0]["variable"] == "fix_ret_12m"


def test_openapi_documentada(client: TestClient) -> None:
    esquema = client.get("/openapi.json").json()
    assert AVISO in esquema["info"]["description"]
    rutas = esquema["paths"]
    for ruta in ("/salud", "/instrumentos", "/simulaciones", "/simulaciones/{simulacion_id}"):
        assert ruta in rutas
    assert "/explicacion" in rutas and "/modelo/metricas" in rutas
    assert rutas["/simulaciones"]["post"]["summary"]


def test_arranque_sin_artefactos(client_sin_modelo: TestClient) -> None:
    salud = client_sin_modelo.get("/salud").json()
    assert salud["modelo_cargado"] is False
    assert salud["version_modelo"] is None
    r = client_sin_modelo.post(
        "/simulaciones", json={"monto": 10000, "plazo_anios": 3, "instrumento": "SPY"}
    )
    assert r.status_code == 503
    assert "modelo no está cargado" in r.json()["detail"]
    assert client_sin_modelo.get("/modelo/metricas").status_code == 503
    # El catálogo sigue disponible.
    assert client_sin_modelo.get("/instrumentos").status_code == 200
