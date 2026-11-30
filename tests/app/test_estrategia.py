"""Pruebas de la página Estrategia y de su lógica pura (API falsa, sin red)."""

import json
from pathlib import Path

from streamlit.testing.v1 import AppTest

from app.components.estrategia import (
    curva_capital,
    curva_df,
    episodios_fuera,
    es_filtro_estres,
    lectura_periodo,
    rejilla_df,
    tabla_metricas,
    texto_episodio,
    veredicto,
)
from app.components.theme import AVISO_LEGAL
from tests.app.conftest import backtest

MAIN = str(Path(__file__).resolve().parents[2] / "app" / "main.py")
PAGINA = "paginas/6_Estrategia.py"


def _abrir() -> AppTest:
    """Corre la app y navega a la página Estrategia."""
    at = AppTest.from_file(MAIN, default_timeout=60)
    at.run()
    at.switch_page(PAGINA)
    at.run()
    return at


def _html(at: AppTest) -> str:
    """Todo el markdown renderizado (incluye el HTML de los componentes)."""
    return "\n".join(m.value for m in at.markdown)


def _figuras(at: AppTest) -> list[dict]:
    """Especificaciones JSON de las gráficas Plotly de la página."""
    return [json.loads(g.proto.spec) for g in at.get("plotly_chart")]


# --- Lógica pura ---


def test_episodio_de_2009_y_test_sin_salidas() -> None:
    datos = backtest()
    val = curva_df(datos["curvas"]["validacion"])
    episodios = episodios_fuera(val)
    assert len(episodios) == 1 and episodios[0]["meses"] == 3
    assert texto_episodio(episodios[0]) == (
        "3 meses en CETES (ene 2009 a mar 2009; señal al cierre de dic 2008)"
    )
    assert episodios_fuera(curva_df(datos["curvas"]["test"])) == []
    assert episodios_fuera(curva_df([])) == []


def test_veredicto_y_lectura_desde_los_numeros() -> None:
    datos = backtest()
    m = datos["metricas"]
    assert veredicto(m["test"]) == "empata"
    assert veredicto(m["validacion"]) == "gana"
    perdedora = json.loads(json.dumps(m["validacion"]))
    perdedora["estrategia"]["sharpe"] = 0.30
    assert veredicto(perdedora) == "pierde"
    assert veredicto({}) == "sin datos"
    texto, tipo = lectura_periodo("Test", m["test"], curva_df(datos["curvas"]["test"]))
    assert "EMPATA" in texto and "nunca se activó" in texto and "Ambas superan a CETES" in texto
    assert tipo == "info"
    texto, tipo = lectura_periodo(
        "Validación", m["validacion"], curva_df(datos["curvas"]["validacion"]), True
    )
    assert "GANA" in texto and "una sola vez" in texto and tipo == "sube"
    assert "sobreestimada" in texto
    assert es_filtro_estres(datos)


def test_tabla_marca_contra_comprar_y_mantener() -> None:
    m = backtest()["metricas"]
    tabla = tabla_metricas(m["validacion"]).set_index("Métrica")
    assert list(tabla.columns) == ["Estrategia P10", "Comprar y mantener", "100 % CETES"]
    assert tabla.loc["Sharpe (sobre CETES)", "Estrategia P10"] == "0.46  ▲ mejor"
    assert tabla.loc["Caída máxima", "Estrategia P10"].endswith("▲ mejor")
    assert tabla.loc["Volatilidad anualizada", "100 % CETES"] == "0.56%  ▲ mejor"
    assert tabla.loc["Rendimiento anualizado", "100 % CETES"].endswith("▼ peor")
    assert "▲" not in tabla.loc["Sharpe (sobre CETES)", "Comprar y mantener"]
    prueba = tabla_metricas(m["test"]).set_index("Métrica")
    assert prueba.loc["Rendimiento anualizado", "Estrategia P10"].endswith("= igual")


def test_rejilla_tolera_vacia_o_incompleta() -> None:
    assert rejilla_df([]).empty
    assert rejilla_df(None).empty
    assert rejilla_df([{"horizonte": "1m", "otra": 1}]).empty
    df = rejilla_df([{"umbral": -0.13, "sharpe": 0.4}, {"umbral": "x", "sharpe": 0.1}])
    assert len(df) == 1 and df["horizonte"].iloc[0] == "—"
    assert len(rejilla_df({"^GSPC": backtest()["rejilla_validacion"]})) == 8


def test_curva_ambos_periodos_con_separador_y_sombreado() -> None:
    datos = backtest()
    fig = curva_capital(datos["curvas"], ["validacion", "test"], "MXN")
    nombres = [t.name for t in fig.data]
    assert "■ Mes en CETES (fuera del índice)" in nombres
    lineas = [s for s in fig.layout.shapes if s.type == "line"]
    rects = [s for s in fig.layout.shapes if s.type == "rect"]
    assert len(lineas) == 1 and len(rects) == 1
    # El test se encadena al último valor de validación.
    val_final = datos["curvas"]["validacion"][-1]["comprar_mantener"]
    test_bh = [t for t in fig.data if t.name == "Comprar y mantener"][1]
    assert abs(test_bh.y[0] - val_final) < 1e-6
    solo_test = curva_capital(datos["curvas"], ["test"], "MXN")
    assert not [s for s in solo_test.layout.shapes if s.type == "line"]


# --- Página ---


def test_pagina_carga_con_curva_tabla_y_lectura(api_falsa) -> None:  # noqa: ANN001
    at = _abrir()
    assert not at.exception, [e.value for e in at.exception]
    assert api_falsa.params_estrategia[-1] == {"ticker": "^GSPC", "moneda": "MXN", "idioma": "es"}
    html = _html(at)
    assert html.count(AVISO_LEGAL) == 1  # solo la barra fija, sin copia al pie del contenido
    assert "P10 a 1 mes &gt; -13.0%" in html or "P10 a 1 mes > -13.0%" in html
    assert "EMPATA" in html and "nunca se activó" in html  # test: empate
    assert "filtro de estrés extremo, no como market timing" in html
    assert "Conclusión de prueba" in html
    assert "▲" in html and "■" in html  # no depende solo del color
    assert len(at.dataframe) == 2  # validación y test
    figuras = _figuras(at)
    assert len(figuras) == 2  # curva de capital y rejilla
    assert "base 100" in figuras[0]["layout"]["yaxis"]["title"]["text"]
    assert "Sharpe" in figuras[1]["layout"]["yaxis"]["title"]["text"]


def test_filtros_cambian_la_peticion(api_falsa) -> None:  # noqa: ANN001
    at = _abrir()
    activo = next(s for s in at.sidebar.selectbox if s.label == "Activo")
    assert activo.options == ["S&P 500", "Nasdaq"]
    activo.set_value("^IXIC").run()
    assert not at.exception
    assert api_falsa.params_estrategia[-1] == {"ticker": "^IXIC", "moneda": "MXN", "idioma": "es"}
    moneda = next(r for r in at.sidebar.radio if r.label == "Moneda")
    moneda.set_value("USD").run()
    assert not at.exception
    assert api_falsa.params_estrategia[-1] == {"ticker": "^IXIC", "moneda": "USD", "idioma": "es"}
    assert "USD es aproximado" in _html(at)


def test_periodo_test_muestra_una_tabla(api_falsa) -> None:  # noqa: ANN001
    at = _abrir()
    periodo = next(r for r in at.sidebar.radio if r.label == "Periodo")
    periodo.set_value("test").run()
    assert not at.exception
    assert len(at.dataframe) == 1
    html = _html(at)
    assert "Indicadores · Test" in html and "■ Empata" in html
    curva = _figuras(at)[0]
    assert not [s for s in curva["layout"].get("shapes", []) if s.get("type") == "line"]


def test_503_mensaje_amable(api_falsa) -> None:  # noqa: ANN001
    api_falsa.codigo_estrategia = 503
    at = _abrir()
    assert not at.exception
    html = _html(at)
    assert "El backtest aún no está disponible" in html
    assert "Servicio no disponible" not in html and "Traceback" not in html
    assert AVISO_LEGAL in html


def test_salud_sin_estrategia_no_llama_al_backtest(api_falsa) -> None:  # noqa: ANN001
    api_falsa.estrategia_disponible = False
    at = _abrir()
    assert not at.exception
    assert api_falsa.params_estrategia == []
    assert "El backtest aún no está disponible" in _html(at)


def test_422_mensaje_amable(api_falsa) -> None:  # noqa: ANN001
    api_falsa.codigo_estrategia = 422
    at = _abrir()
    assert not at.exception
    html = _html(at)
    assert "Combinación no disponible" in html and AVISO_LEGAL in html


def test_api_caida(api_caida) -> None:  # noqa: ANN001
    at = _abrir()
    assert not at.exception
    html = _html(at)
    assert "No pudimos conectar" in html and "SIN CONEXIÓN" in html
    assert AVISO_LEGAL in html
