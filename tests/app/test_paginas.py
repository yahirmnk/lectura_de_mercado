"""Pruebas de las páginas con `streamlit.testing.v1.AppTest` y la API falsa (sin red)."""

import json
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from app.components import api
from app.components.api import MOTIVO_CORTO_NO_DISPONIBLE
from app.components.theme import AVISO_LEGAL

MAIN = str(Path(__file__).resolve().parents[2] / "app" / "main.py")
PAGINAS = [
    "paginas/1_Inicio.py",
    "paginas/2_Simulador.py",
    "paginas/3_Comparador.py",
    "paginas/4_Asistente_IA.py",
    "paginas/5_Modelo.py",
    "paginas/6_Estrategia.py",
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
    at = _abrir("paginas/2_Simulador.py")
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
    at = _abrir("paginas/2_Simulador.py")
    at.switch_page("paginas/4_Asistente_IA.py")
    at.run()
    assert not at.exception
    assert ("POST", "/explicacion") in api_falsa.llamadas
    assert "Explicación automática (plantilla)" in _html(at)
    texto = at.chat_message[0].markdown[0].value
    assert r"\$10,000" in texto  # '$' escapado para que no se lea como LaTeX


def test_asistente_muestra_insignia_de_gemini(api_falsa) -> None:  # noqa: ANN001
    api_falsa.fuente_explicacion, api_falsa.modelo_llm = "llm", "gemini-3.8-flash"
    at = _abrir("paginas/2_Simulador.py")
    at.switch_page("paginas/4_Asistente_IA.py")
    at.run()
    assert not at.exception
    html = _html(at)
    assert "Generado con IA (Gemini)" in html
    assert "Explicación automática (plantilla)" not in html


def test_comparador_filtra_por_perfil(api_falsa) -> None:  # noqa: ANN001
    at = _abrir("paginas/3_Comparador.py")
    at.sidebar.multiselect[0].set_value(["conservador"]).run()
    assert not at.exception
    opciones = at.main.multiselect[0].options
    assert opciones == ["CETES28 · CETES a 28 días"]


@pytest.mark.parametrize("pagina", PAGINAS)
def test_api_caida_mensaje_amable(api_caida, pagina: str) -> None:  # noqa: ANN001
    at = _abrir(pagina)
    assert not at.exception
    html = _html(at)
    if pagina != "paginas/4_Asistente_IA.py":  # el asistente sin historial pide simular
        assert "No pudimos conectar" in html
    assert "SIN CONEXIÓN" in html
    assert "Traceback" not in html
    assert AVISO_LEGAL in html


# --- Horizonte corto plazo (Mejora 1) ---

TODOS_HORIZONTES = {"largo_12m", "corto_3m", "corto_1m"}


def _radio_horizonte(at: AppTest):  # noqa: ANN202 - elemento de AppTest
    """Radio «Horizonte de la proyección» de la página."""
    return next(r for r in at.radio if r.label == "Horizonte de la proyección")


def _eje_x_abanico(at: AppTest) -> str:
    """Título del eje X del abanico (primera gráfica Plotly de la página)."""
    figura = json.loads(at.get("plotly_chart")[0].proto.spec)
    return figura["layout"]["xaxis"]["title"]["text"]


def test_simulador_selector_horizonte_sin_cortos(api_falsa) -> None:  # noqa: ANN001
    # API sin la ruta /simulaciones/horizontes (404): solo el largo plazo disponible.
    at = _abrir("paginas/2_Simulador.py")
    assert not at.exception
    radio = _radio_horizonte(at)
    assert radio.value == "largo_12m"
    assert any("próximamente" in o for o in radio.options)
    assert _eje_x_abanico(at) == "Años"
    radio.set_value("corto_3m").run()
    assert not at.exception
    html = _html(at)
    assert MOTIVO_CORTO_NO_DISPONIBLE in html
    assert AVISO_LEGAL in html
    assert "Traceback" not in html and "Servicio no disponible" not in html
    assert all("horizonte" not in c for c in api_falsa.cuerpos_simulacion)


def test_simulador_corto_503_nota_amable(api_falsa) -> None:  # noqa: ANN001
    # La ruta dice que está disponible pero el POST responde 503: nota, no error crudo.
    api_falsa.horizontes_disponibles = TODOS_HORIZONTES
    at = _abrir("paginas/2_Simulador.py")
    api_falsa.horizontes_disponibles = {"largo_12m"}  # el POST falla con 503
    _radio_horizonte(at).set_value("corto_1m").run()
    assert not at.exception
    html = _html(at)
    assert "Corto plazo · aún no disponible" in html
    assert "Servicio no disponible" not in html


def test_simulador_corto_disponible(api_falsa) -> None:  # noqa: ANN001
    api_falsa.horizontes_disponibles = TODOS_HORIZONTES
    at = _abrir("paginas/2_Simulador.py")
    _radio_horizonte(at).set_value("corto_3m").run()
    assert not at.exception
    html = _html(at)
    assert "Resultado · SPY" in html and "3 meses" in html
    assert "Horizonte corto · 3 meses" in html
    assert "variables técnicas" in html
    assert "Nota de moneda de prueba." in html
    # Plazo fijo en lugar del slider de años.
    assert not [s for s in at.slider if s.label == "Plazo (años)"]
    fijo = next(t for t in at.text_input if t.label.startswith("Plazo (fijo"))
    assert fijo.disabled and fijo.value == "3 meses"
    assert _eje_x_abanico(at) == "Meses"
    # CETES se simula con el mismo horizonte.
    cuerpos = api_falsa.cuerpos_simulacion
    assert {"instrumento": "CETES28", "horizonte": "corto_3m"}.items() <= cuerpos[-1].items()
    historial = at.session_state["historial_simulaciones"]
    assert {(h["instrumento"], h["horizonte"]) for h in historial[:2]} == {
        ("SPY", "corto_3m"),
        ("CETES28", "corto_3m"),
    }
    # 1 mes: eje en semanas.
    _radio_horizonte(at).set_value("corto_1m").run()
    assert not at.exception
    assert _eje_x_abanico(at) == "Semanas"
    assert "Horizonte corto · 1 mes" in _html(at)


def test_simulador_memo_por_horizonte(api_falsa) -> None:  # noqa: ANN001
    api_falsa.horizontes_disponibles = TODOS_HORIZONTES
    at = _abrir("paginas/2_Simulador.py")
    posts_largo = api_falsa.llamadas.count(("POST", "/simulaciones"))
    _radio_horizonte(at).set_value("corto_3m").run()
    posts_corto = api_falsa.llamadas.count(("POST", "/simulaciones"))
    assert posts_corto > posts_largo  # otro horizonte → otra simulación
    _radio_horizonte(at).set_value("largo_12m").run()
    _radio_horizonte(at).set_value("corto_3m").run()
    assert not at.exception
    assert api_falsa.llamadas.count(("POST", "/simulaciones")) == posts_corto
    llaves = at.session_state["_simulaciones_memo"].keys()
    assert {ll[-1] for ll in llaves} == {"largo_12m", "corto_3m"}


def test_asistente_muestra_horizonte(api_falsa) -> None:  # noqa: ANN001
    api_falsa.horizontes_disponibles = TODOS_HORIZONTES
    at = _abrir("paginas/2_Simulador.py")
    _radio_horizonte(at).set_value("corto_1m").run()
    at.switch_page("paginas/4_Asistente_IA.py")
    at.run()
    assert not at.exception
    assert "Horizonte corto · 1 mes" in _html(at)
    assert "(corto plazo)" in at.selectbox[0].options[0]


def test_comparador_horizonte_corto(api_falsa) -> None:  # noqa: ANN001
    at = _abrir("paginas/3_Comparador.py")
    _radio_horizonte(at).set_value("corto_3m").run()
    assert not at.exception
    assert MOTIVO_CORTO_NO_DISPONIBLE in _html(at)  # sin cortos: usa el largo plazo
    api_falsa.horizontes_disponibles = TODOS_HORIZONTES
    api.limpiar_cache()  # los horizontes se guardan en caché
    at = _abrir("paginas/3_Comparador.py")
    _radio_horizonte(at).set_value("corto_3m").run()
    assert not at.exception
    assert "3 meses · corto plazo" in _html(at)
    assert all(c.get("horizonte") == "corto_3m" for c in api_falsa.cuerpos_simulacion[-3:])


# --- Idioma y modo (estética) ---

AVISO_EN = "Educational tool. Not financial advice."


def _abrir_con(pagina: str, **params: str) -> AppTest:
    """Corre la app con query params (?idioma=en&tema=claro) y navega a `pagina`."""
    at = AppTest.from_file(MAIN, default_timeout=60)
    for clave, valor in params.items():
        at.query_params[clave] = valor
    at.run()
    if pagina != PAGINAS[0]:
        at.switch_page(pagina)
        at.run()
    return at


@pytest.mark.parametrize("pagina", PAGINAS)
def test_paginas_en_ingles_y_modo_claro(api_falsa, pagina: str) -> None:  # noqa: ANN001
    at = _abrir_con(pagina, idioma="en", tema="claro")
    assert not at.exception, [e.value for e in at.exception]
    html = _html(at)
    assert AVISO_EN in html and AVISO_LEGAL not in html
    assert "--pa-bg:#F5F4FA" in html  # variables del modo claro
    assert at.session_state["idioma"] == "en" and at.session_state["tema"] == "claro"


def test_preferencias_persisten_al_cambiar_de_pagina(api_falsa) -> None:  # noqa: ANN001
    at = _abrir_con(PAGINAS[0], idioma="en")
    assert "Your savings" in _html(at)
    at.switch_page("paginas/2_Simulador.py")
    at.run()
    assert not at.exception
    html = _html(at)
    assert "Result · SPY" in html and AVISO_EN in html
    assert _radio_horizonte_en(at).value == "largo_12m"


def _radio_horizonte_en(at: AppTest):  # noqa: ANN202 - elemento de AppTest
    """Radio «Projection horizon» (inglés)."""
    return next(r for r in at.radio if r.label == "Projection horizon")


def test_interruptor_de_modo_cambia_las_variables(api_falsa) -> None:  # noqa: ANN001
    at = _abrir_con(PAGINAS[0])
    assert "--pa-bg:#0A0A0F" in _html(at)  # oscuro por defecto
    interruptor = next(t for t in at.sidebar.toggle if t.label == "Modo oscuro")
    assert interruptor.value is True
    interruptor.set_value(False).run()
    assert not at.exception
    assert "--pa-bg:#F5F4FA" in _html(at)
    assert at.session_state["tema"] == "claro"
    at.switch_page("paginas/5_Modelo.py")
    at.run()
    assert "--pa-bg:#F5F4FA" in _html(at)  # se mantiene al cambiar de página


def test_asistente_pide_la_explicacion_en_ingles(api_falsa) -> None:  # noqa: ANN001
    api_falsa.fuente_explicacion = "llm"
    at = _abrir_con("paginas/2_Simulador.py", idioma="en")
    at.switch_page("paginas/4_Asistente_IA.py")
    at.run()
    assert not at.exception
    assert api_falsa.cuerpos_explicacion[-1]["idioma"] == "en"
    html = _html(at)
    assert "AI-generated (Gemini)" in html
    assert "If you invest" in at.chat_message[0].markdown[0].value


def test_cache_de_explicacion_distingue_idioma(api_falsa) -> None:  # noqa: ANN001
    at = _abrir("paginas/2_Simulador.py")
    at.switch_page("paginas/4_Asistente_IA.py")
    at.run()
    assert api_falsa.cuerpos_explicacion[-1]["idioma"] == "es"
    assert "Explicación automática (plantilla)" in _html(at)
    at.session_state["idioma"] = "en"
    at.run()
    assert not at.exception
    assert [c["idioma"] for c in api_falsa.cuerpos_explicacion] == ["es", "en"]
    assert "Automatic explanation (template)" in _html(at)


def test_api_caida_en_ingles(api_caida) -> None:  # noqa: ANN001
    at = _abrir_con(PAGINAS[0], idioma="en")
    assert not at.exception
    html = _html(at)
    assert "We could not connect" in html and "OFFLINE" in html and AVISO_EN in html


@pytest.mark.parametrize("pagina", PAGINAS)
def test_aviso_legal_una_sola_vez(pagina: str, api_falsa) -> None:  # noqa: ANN001
    """Solo la barra fija lleva el aviso: sin copia al pie del contenido ni en la barra lateral."""
    at = _abrir_con(pagina)
    assert not at.exception, [e.value for e in at.exception]
    assert _html(at).count(AVISO_LEGAL) == 1
    assert all(AVISO_LEGAL not in c.value for c in at.caption)


def test_estrategia_en_ingles_conclusion_de_la_api_en_ingles(api_falsa) -> None:  # noqa: ANN001
    at = _abrir_con("paginas/6_Estrategia.py", idioma="en")
    assert not at.exception, [e.value for e in at.exception]
    assert api_falsa.params_estrategia[-1]["idioma"] == "en"
    html = _html(at)
    assert "Test conclusion: on test it ties with buy-and-hold." in html
    assert "Conclusión de prueba" not in html


# --- Modo básico (uiMode = 'basic') ---
PAGINAS_BASICAS = PAGINAS[:4]


@pytest.mark.parametrize("pagina", PAGINAS_BASICAS)
def test_modo_basico_paginas_cargan(api_falsa, pagina: str) -> None:  # noqa: ANN001
    at = _abrir_con(pagina, ui="basic")
    assert not at.exception, [e.value for e in at.exception]
    assert at.session_state["uiMode"] == "basic"
    html = _html(at)
    assert AVISO_LEGAL in html
    assert "Modo básico" in html  # aviso del modo visible
    assert any(b.label == "Modo profesional" for b in at.button)  # volver con un clic


def test_modo_basico_simulador_lenguaje_sencillo(api_falsa) -> None:  # noqa: ANN001
    at = _abrir_con("paginas/2_Simulador.py", ui="basic")
    assert not at.exception
    html = _html(at)
    assert "Lo más probable" in html and "Si te va mal" in html
    assert "En pocas palabras" in html
    assert not at.radio  # sin selector de horizonte
    assert not at.dataframe  # sin tabla técnica
    assert not at.sidebar.multiselect  # sin filtros avanzados


def test_modo_basico_oculta_detalles_tecnicos(api_falsa) -> None:  # noqa: ANN001
    at = _abrir_con(PAGINAS[0], ui="basic")
    assert not at.exception
    html = _html(at)
    assert "pa-badges pa-estado" not in html  # sin insignias técnicas del servicio


def test_volver_a_modo_profesional_con_un_clic(api_falsa) -> None:  # noqa: ANN001
    at = _abrir_con("paginas/2_Simulador.py", ui="basic")
    boton = next(b for b in at.button if b.label == "Modo profesional")
    boton.click().run()
    assert not at.exception
    assert at.session_state["uiMode"] == "pro"
    assert at.radio  # vuelve el selector de horizonte
    assert at.dataframe  # vuelve la tabla


def test_interruptor_modo_basico_en_la_barra_lateral(api_falsa) -> None:  # noqa: ANN001
    at = _abrir_con(PAGINAS[0])
    interruptor = next(t for t in at.sidebar.toggle if t.label == "Modo básico")
    assert interruptor.value is False
    interruptor.set_value(True).run()
    assert not at.exception
    assert at.session_state["uiMode"] == "basic"
    at.switch_page("paginas/2_Simulador.py")
    at.run()
    assert at.session_state["uiMode"] == "basic"  # persiste entre páginas
    assert "Lo más probable" in _html(at)


def test_modo_basico_en_ingles(api_falsa) -> None:  # noqa: ANN001
    at = _abrir_con("paginas/2_Simulador.py", ui="basic", idioma="en")
    assert not at.exception
    html = _html(at)
    assert "Most likely" in html and "In a nutshell" in html
    assert any(b.label == "Professional mode" for b in at.button)


@pytest.mark.parametrize("pagina", PAGINAS)
def test_enlace_a_la_pagina_principal(api_falsa, pagina: str) -> None:  # noqa: ANN001
    at = _abrir_con(pagina)
    assert not at.exception
    html = _html(at)
    assert 'class="pa-volver-inicio"' in html
    assert "Volver a la página principal" in html
