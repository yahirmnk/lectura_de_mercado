"""Pruebas de las páginas con `streamlit.testing.v1.AppTest` y la API falsa (sin red)."""

from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from app.components.theme import AVISO_LEGAL

MAIN = str(Path(__file__).resolve().parents[2] / "app" / "main.py")
PAGINAS = [
    "pages/1_Inicio.py",
    "pages/2_Simulador.py",
    "pages/3_Comparador.py",
    "pages/4_Asistente_IA.py",
    "pages/5_Modelo.py",
]


def _abrir(pagina: str) -> AppTest:
    """Corre la app y navega a `pagina`."""
    at = AppTest.from_file(MAIN, default_timeout=60)
    at.run()
    if pagina != PAGINAS[0]:
        at.switch_page(pagina)
        at.run()
    return at


def _html(at: AppTest) -> str:
    """Todo el markdown renderizado (incluye el HTML de los componentes)."""
    return "\n".join(m.value for m in at.markdown)


@pytest.mark.parametrize("pagina", PAGINAS)
def test_pagina_carga_con_aviso(api_falsa, pagina: str) -> None:  # noqa: ANN001 - fixture
    at = _abrir(pagina)
    assert not at.exception, [e.value for e in at.exception]
    assert AVISO_LEGAL in _html(at)


def test_simulador_guarda_id_y_compara_con_cetes(api_falsa) -> None:  # noqa: ANN001
    at = _abrir("pages/2_Simulador.py")
    assert not at.exception
    sim_id = at.session_state["ultima_simulacion_id"]
    historial = at.session_state["historial_simulaciones"]
    assert {h["instrumento"] for h in historial} == {"SPY", "CETES28"}
    assert sim_id in {h["id"] for h in historial}
    html = _html(at)
    assert "Nota de moneda de prueba." in html  # nota_moneda visible
    assert "▲" in html or "▼" in html  # no depende solo del color
    # Un rerun no vuelve a simular (memo por sesión).
    posts = api_falsa.llamadas.count(("POST", "/simulaciones"))
    at.run()
    assert api_falsa.llamadas.count(("POST", "/simulaciones")) == posts


def test_asistente_explica_la_ultima_simulacion(api_falsa) -> None:  # noqa: ANN001
    at = _abrir("pages/2_Simulador.py")
    at.switch_page("pages/4_Asistente_IA.py")
    at.run()
    assert not at.exception
    assert ("POST", "/explicacion") in api_falsa.llamadas
    assert "Explicación automática (plantilla)" in _html(at)
    texto = at.chat_message[0].markdown[0].value
    assert r"\$10,000" in texto  # '$' escapado para que no se lea como LaTeX


def test_asistente_muestra_insignia_de_gemini(api_falsa) -> None:  # noqa: ANN001
    api_falsa.fuente_explicacion, api_falsa.modelo_llm = "llm", "gemini-3.8-flash"
    at = _abrir("pages/2_Simulador.py")
    at.switch_page("pages/4_Asistente_IA.py")
    at.run()
    assert not at.exception
    html = _html(at)
    assert "Generado con IA (Gemini)" in html
    assert "Explicación automática (plantilla)" not in html


def test_comparador_filtra_por_perfil(api_falsa) -> None:  # noqa: ANN001
    at = _abrir("pages/3_Comparador.py")
    at.sidebar.multiselect[0].set_value(["conservador"]).run()
    assert not at.exception
    opciones = at.main.multiselect[0].options
    assert opciones == ["CETES28 · CETES a 28 días"]


@pytest.mark.parametrize("pagina", PAGINAS)
def test_api_caida_mensaje_amable(api_caida, pagina: str) -> None:  # noqa: ANN001
    at = _abrir(pagina)
    assert not at.exception
    html = _html(at)
    if pagina != "pages/4_Asistente_IA.py":  # el asistente sin historial pide simular
        assert "No pudimos conectar" in html
    assert "SIN CONEXIÓN" in html
    assert "Traceback" not in html
    assert AVISO_LEGAL in html
