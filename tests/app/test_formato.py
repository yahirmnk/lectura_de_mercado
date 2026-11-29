"""Pruebas de las funciones de formato/transformación y de las figuras."""

import pytest

from app.components import formato as f
from app.components import graficas as g
from tests.app.conftest import INSTRUMENTOS, mercado, metricas, simulacion


def test_flechas_y_porcentajes() -> None:
    assert f.flecha(0.1) == "▲" and f.flecha(-0.1) == "▼" and f.flecha(0) == "■"
    assert f.flecha(None) == "■"
    assert f.pct(0.034) == "3.4%"
    assert f.pct(0.034, signo=True) == "+3.4%"
    assert f.pct_flecha(-0.02) == "▼ -2.0%"
    assert f.pct(None) == "—"


def test_dinero_y_plazo() -> None:
    assert f.dinero(12345.6, "MXN") == "$12,346 MXN"
    assert f.dinero(-50, "USD") == "-$50 USD"
    assert f.dinero(float("nan")) == "—"
    assert f.plazo_texto(1) == "1 año" and f.plazo_texto(2.5) == "2.5 años"


def test_inflacion_y_rendimiento_real() -> None:
    assert f.valor_inflacion(10_000, 0.04, 2) == pytest.approx(10_816)
    assert f.valor_inflacion(10_000, None, 2) is None
    assert f.curva_inflacion(100, 0.1, [0, 1]) == pytest.approx([100, 110])
    assert f.rendimiento_real(0.1, 0.1, 1) == pytest.approx(0.0)
    assert f.rendimiento_real(0.21, 0.1, 2) == pytest.approx(0.0)


def test_filtrar_instrumentos() -> None:
    assert [i["clave"] for i in f.filtrar_instrumentos(INSTRUMENTOS, ["conservador"])] == [
        "CETES28"
    ]
    assert len(f.filtrar_instrumentos(INSTRUMENTOS, [], ["etf"])) == 2
    assert f.filtrar_instrumentos(INSTRUMENTOS) == INSTRUMENTOS


def test_mejor_en_respeta_direccion() -> None:
    assert f.mejor_en("pinball_media", 0.036, 0.0346) == "▼ Baseline"
    assert f.mejor_en("pinball_q90", 0.0118, 0.0121) == "▲ Modelo"
    assert f.mejor_en("r2_log", -1.0, -2.0) == "▲ Modelo"
    # Cobertura: gana la más cercana al 80 %.
    assert f.mejor_en("cobertura_p10_p90", 0.853, 0.899) == "▲ Modelo"
    assert f.mejor_en("rmse_log", None, 0.1) == "—"


def test_tabla_modelo_vs_baseline() -> None:
    tabla = f.tabla_modelo_vs_baseline(metricas()["metricas_test"], "^GSPC")
    fila = tabla.set_index("Métrica").loc["Pinball media"]
    assert fila["Mejor"] == "▼ Baseline"
    assert "Cobertura P10–P90" in set(tabla["Métrica"])


def test_kmeans_df_rango() -> None:
    df = f.kmeans_df(metricas()["kmeans"]["metricas_por_k"], 3, 5)
    assert list(df["k"]) == [3, 4, 5]
    assert f.kmeans_df([], 2, 6).empty


def test_poder_adquisitivo_pierde_sin_rendimiento() -> None:
    df = f.poder_adquisitivo(mercado()["historia"], 10_000)
    assert df["colchon_real"].iloc[0] == pytest.approx(10_000)
    assert df["colchon_real"].iloc[-1] < 10_000  # la inflación erosiona el ahorro
    assert df["cetes_real"].iloc[-1] > df["colchon_real"].iloc[-1]
    assert f.poder_adquisitivo([], 10_000).empty


def test_resumen_simulaciones_y_etiquetas() -> None:
    sims = [simulacion(1000, 3, "SPY"), simulacion(1000, 3, "CETES28")]
    tabla = f.resumen_simulaciones(sims)
    assert list(tabla["Moneda"]) == ["USD", "MXN"]
    assert "SPY · 1,000 USD · 3 años" in f.etiqueta_simulacion(sims[0])
    assert f.markdown_seguro("cuesta $5") == r"cuesta \$5"
    assert f.markdown_seguro(r"ya \$5") == r"ya \$5"


def test_figuras_se_construyen() -> None:
    sim = simulacion(1000, 3, "SPY")
    cetes = simulacion(1000, 3, "CETES28")
    fig = g.abanico(sim, 0.04, cetes, mostrar_muestras=True)
    nombres = {t.name for t in fig.data}
    assert "● Central (P50)" in nombres and "CETES 28 (mismo monto, MXN)" in nombres
    assert fig.layout.template.layout.paper_bgcolor is not None
    assert fig.layout.paper_bgcolor == "rgba(0,0,0,0)"
    assert len(g.mapa_riesgo(INSTRUMENTOS).data) == 2  # dos perfiles: moderado y conservador
    assert len(g.rango_escenarios([sim, cetes]).data) == 2
    m = metricas()
    assert g.kmeans_metricas(f.kmeans_df(m["kmeans"]["metricas_por_k"], 2, 6), 3).data
    assert g.shap_barras(m["shap_top"], 5).data
    assert g.cobertura(m["metricas_test"]["modelo"]["global"], {}).data


def test_plazo_y_eje_por_horizonte() -> None:
    largo = {"plazo_anios": 5.0}
    tres = {"horizonte": "corto_3m", "plazo_meses": 3, "plazo_anios": 0.25}
    uno = {"horizonte": "corto_1m", "plazo_anios": 1 / 12}  # sin plazo_meses
    assert f.plazo_simulacion(largo) == "5 años" and not f.es_corto(largo)
    assert f.plazo_simulacion(tres) == "3 meses" and f.es_corto(tres)
    assert f.plazo_simulacion(uno) == "1 mes"
    assert f.eje_tiempo(largo) == (1.0, "Años")
    assert f.eje_tiempo(tres) == (12.0, "Meses")
    assert f.eje_tiempo(uno) == (52.0, "Semanas")
    assert "3 meses (corto plazo)" in f.etiqueta_simulacion({**tres, "instrumento": "SPY"})
