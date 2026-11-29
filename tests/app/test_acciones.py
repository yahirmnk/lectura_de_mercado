"""Pruebas de la interfaz con acciones individuales (Mejora 2) y la API falsa extendida."""

from pathlib import Path

import pandas as pd
from streamlit.testing.v1 import AppTest

from app.components import formato as f
from app.components import graficas as g
from app.components.theme import AVISO_LEGAL
from tests.app.conftest import ACCIONES, INSTRUMENTOS, NOTA_SESGO_API, metricas_nuevas

MAIN = str(Path(__file__).resolve().parents[2] / "app" / "main.py")
SIMULADOR = "paginas/2_Simulador.py"
COMPARADOR = "paginas/3_Comparador.py"
MODELO = "paginas/5_Modelo.py"
TODOS_HORIZONTES = {"largo_12m", "corto_3m", "corto_1m"}
DESTACADA = "pa-nota-aviso pa-nota-destacada"


def _abrir(pagina: str, estado: dict | None = None) -> AppTest:
    """Corre la app (con estado de sesión inicial opcional) y navega a `pagina`."""
    at = AppTest.from_file(MAIN, default_timeout=60)
    for clave, valor in (estado or {}).items():
        at.session_state[clave] = valor
    at.run()
    at.switch_page(pagina)
    at.run()
    return at


def _html(at: AppTest) -> str:
    """Todo el markdown renderizado."""
    return "\n".join(m.value for m in at.markdown)


def _simular(at: AppTest, instrumento: str) -> AppTest:
    """Elige `instrumento` en el formulario del Simulador y presiona «Simular»."""
    caja = next(s for s in at.selectbox if s.label == "Instrumento")
    caja.set_value(instrumento)
    next(b for b in at.button if b.label == "▶ Simular").click()
    at.run()
    return at


def _radio_horizonte(at: AppTest):  # noqa: ANN202 - elemento de AppTest
    """Radio «Horizonte de la proyección»."""
    return next(r for r in at.radio if r.label == "Horizonte de la proyección")


# --- Simulador ---


def test_selectores_incluyen_acciones(api_falsa) -> None:  # noqa: ANN001 - fixture
    at = _abrir(SIMULADOR)
    assert not at.exception
    opciones = next(s for s in at.selectbox if s.label == "Instrumento").options
    assert "MSFT · Acción individual · software (EE. UU.) · Acción individual (USD)" in opciones
    assert any(o.startswith("WALMEX.MX") and o.endswith("(MXN)") for o in opciones)
    tipos = next(m for m in at.sidebar.multiselect if m.label == "Tipo de instrumento")
    assert "Acción individual" in tipos.options
    perfiles = next(m for m in at.sidebar.multiselect if m.label.startswith("Perfil"))
    assert perfiles.options == ["Conservador", "Moderado-conservador", "Moderado", "Agresivo"]


def test_filtro_tipo_accion(api_falsa) -> None:  # noqa: ANN001
    at = _abrir(SIMULADOR)
    tipos = next(m for m in at.sidebar.multiselect if m.label == "Tipo de instrumento")
    tipos.set_value(["accion"]).run()
    assert not at.exception
    opciones = next(s for s in at.selectbox if s.label == "Instrumento").options
    assert [o.split(" · ")[0] for o in opciones] == ["MSFT", "NVDA", "WALMEX.MX"]


def test_simulador_walmex_en_mxn_con_nota_de_sesgo(api_falsa) -> None:  # noqa: ANN001
    at = _simular(_abrir(SIMULADOR), "WALMEX.MX")
    assert not at.exception, [e.value for e in at.exception]
    html = _html(at)
    assert "Resultado · WALMEX.MX · $10,000 MXN" in html
    assert "Moneda · MXN" in html
    assert NOTA_SESGO_API in html
    assert "sesgo de supervivencia y riesgo concentrado" in html.lower()
    assert DESTACADA in html
    assert "WALMEX.MX contra CETES 28 y la inflación" in html
    assert "⚠ Acción individual" in html and "Año 1: modelo ML" in html
    assert "Monto a invertir (MXN)" in [n.label for n in at.number_input]
    tabla = at.dataframe[0].value
    assert "Valor final (MXN)" in tabla.columns
    assert any(c["instrumento"] == "WALMEX.MX" for c in api_falsa.cuerpos_simulacion)
    assert AVISO_LEGAL in html


def test_simulador_nvda_usd_baseline(api_falsa) -> None:  # noqa: ANN001
    at = _simular(_abrir(SIMULADOR), "NVDA")
    assert not at.exception
    html = _html(at)
    assert "Resultado · NVDA · $10,000 USD" in html
    assert "Año 1: baseline histórico" in html
    assert "NVDA contra el S&amp;P 500 o el Nasdaq (SPY o QQQ)" in html


def test_simulador_indice_sin_nota_de_sesgo(api_falsa) -> None:  # noqa: ANN001
    at = _abrir(SIMULADOR)
    html = _html(at)
    assert NOTA_SESGO_API not in html and DESTACADA not in html


def test_simulador_accion_deshabilita_horizontes_cortos(api_falsa) -> None:  # noqa: ANN001
    api_falsa.horizontes_disponibles = TODOS_HORIZONTES
    estado = {"simulador": {"monto": 10_000.0, "plazo": 5.0, "instrumento": "MSFT"}}
    at = _abrir(SIMULADOR, estado)
    radio = _radio_horizonte(at)
    cortos = [o for o in radio.options if "no disponible para acciones" in o]
    assert len(cortos) == 2
    radio.set_value("corto_3m").run()
    assert not at.exception
    html = _html(at)
    assert "solo tienen proyección de largo plazo" in html
    assert "Resultado · MSFT" in html and "Horizonte largo · 12 meses" in html
    assert "Servicio no disponible" not in html
    assert all("horizonte" not in c for c in api_falsa.cuerpos_simulacion)
    assert [s for s in at.slider if s.label == "Plazo (años)"]  # slider de años, no fijo


def test_simulador_cambiar_a_accion_en_corto_usa_largo(api_falsa) -> None:  # noqa: ANN001
    api_falsa.horizontes_disponibles = TODOS_HORIZONTES
    at = _abrir(SIMULADOR)
    _radio_horizonte(at).set_value("corto_1m").run()
    assert "Horizonte corto · 1 mes" in _html(at)
    _simular(at, "NVDA")
    assert not at.exception
    html = _html(at)
    assert "solo tienen proyección de largo plazo" in html
    assert "Resultado · NVDA" in html
    nvda = [c for c in api_falsa.cuerpos_simulacion if c["instrumento"] == "NVDA"]
    assert nvda and all("horizonte" not in c for c in nvda)


def test_simulador_api_vieja_sin_acciones(api_falsa) -> None:  # noqa: ANN001
    api_falsa.api_vieja = True
    at = _abrir(SIMULADOR)
    assert not at.exception
    opciones = next(s for s in at.selectbox if s.label == "Instrumento").options
    assert not any("Acción individual" in o for o in opciones)


# --- Comparador ---


def _comparar(at: AppTest, claves: list[str]) -> AppTest:
    """Elige instrumentos en el Comparador y presiona «Comparar»."""
    next(m for m in at.main.multiselect if m.label == "Instrumentos a comparar").set_value(claves)
    next(b for b in at.button if b.label == "▶ Comparar").click()
    at.run()
    return at


def test_comparador_con_acciones_nota_una_vez(api_falsa) -> None:  # noqa: ANN001
    at = _comparar(_abrir(COMPARADOR), ["SPY", "NVDA", "WALMEX.MX"])
    assert not at.exception, [e.value for e in at.exception]
    html = _html(at)
    assert html.count("Acciones individuales · sesgo de supervivencia") == 1
    assert html.count(NOTA_SESGO_API) == 1
    assert "NVDA contra el S&amp;P 500 o el Nasdaq" in html
    assert "WALMEX.MX contra CETES 28 y la inflación" in html
    assert "Mezclas instrumentos en dólares (USD) y en pesos (MXN)" in html
    assert "incluyen dividendos reinvertidos" in html
    tabla: pd.DataFrame = at.dataframe[0].value
    monedas = dict(zip(tabla["Instrumento"], tabla["Moneda"], strict=True))
    assert monedas == {"SPY": "USD", "NVDA": "USD", "WALMEX.MX": "MXN"}
    fila = tabla.set_index("Instrumento").loc["WALMEX.MX"]
    assert fila["P50"].endswith("MXN")
    opciones = next(m for m in at.main.multiselect if m.label == "Instrumentos a comparar").options
    assert "MSFT · Acción individual · software (EE. UU.) · Acción individual" in opciones


def test_comparador_sin_acciones_sin_nota(api_falsa) -> None:  # noqa: ANN001
    at = _abrir(COMPARADOR)
    assert NOTA_SESGO_API not in _html(at)


def test_comparador_corto_omite_acciones(api_falsa) -> None:  # noqa: ANN001
    api_falsa.horizontes_disponibles = TODOS_HORIZONTES
    at = _comparar(_abrir(COMPARADOR), ["SPY", "MSFT"])
    _radio_horizonte(at).set_value("corto_3m").run()
    assert not at.exception
    html = _html(at)
    assert "se omiten de esta comparación de corto plazo: MSFT" in html
    assert NOTA_SESGO_API not in html
    assert api_falsa.cuerpos_simulacion[-1] == {
        "monto": 10_000.0,
        "plazo_anios": 5.0,
        "instrumento": "SPY",
        "horizonte": "corto_3m",
    }


def test_comparador_mapa_con_seis_perfiles(api_falsa) -> None:  # noqa: ANN001
    at = _abrir(COMPARADOR)
    html = _html(at)
    assert "● conservador" in html and "■ moderado-conservador" in html
    assert "▼ agresivo" in html
    assert "Advertencia K-Means de prueba" in html


# --- Modelo ---


def test_modelo_con_secciones_de_acciones(api_falsa) -> None:  # noqa: ANN001
    at = _abrir(MODELO)
    assert not at.exception, [e.value for e in at.exception]
    html = _html(at)
    assert "Acciones individuales · MSFT, NVDA y WALMEX.MX" in html
    assert "▲ MSFT: el modelo supera a su baseline" in html
    assert "■ NVDA: usa el baseline" in html
    assert "▼ WALMEX.MX: el modelo se eligió en validación, pero en el test único pierde" in html
    assert "Nota de acciones de prueba." in html
    assert "Corto plazo · 1 y 3 meses · test único" in html
    assert "Conclusión corto de prueba." in html and "Nota de mediana de prueba." in html
    assert "Advertencia K-Means de prueba" in html
    assert "k = 3 · fijado por interpretabilidad" in html
    assert "Óptimo por métricas: k = 6" in html and "k elegido = 3" in html
    kmeans = next(d.value for d in at.dataframe if "Elegido" in d.value.columns)
    assert "★ usado" in list(kmeans["Elegido"]) and "◇ óptimo" in list(kmeans["Elegido"])
    tablas = [d.value for d in at.dataframe]
    validacion = next(t for t in tablas if "Elegida en validación" in t.columns)
    assert list(validacion["Elegida en validación"]) == ["★ modelo", "★ baseline", "★ modelo"]
    test = next(t for t in tablas if "Mejor en test" in t.columns)
    assert list(test["Mejor en test"]) == ["▲ Modelo", "■ Usa el baseline", "▼ Baseline"]
    assert AVISO_LEGAL in html


def test_modelo_api_vieja_muestra_lo_de_antes(api_falsa) -> None:  # noqa: ANN001
    api_falsa.api_vieja = True
    at = _abrir(MODELO)
    assert not at.exception
    html = _html(at)
    assert "Acciones individuales" not in html and "Corto plazo · 1 y 3" not in html
    assert "k elegido = 3" in html
    assert "Advertencia del agrupamiento" not in html
    assert AVISO_LEGAL in html


# --- Funciones puras ---


def test_funciones_de_acciones() -> None:
    msft, _, walmex = ACCIONES
    spy = INSTRUMENTOS[1]
    assert f.es_accion(msft) and not f.es_accion(spy)
    assert f.horizonte_permitido(msft, "largo_12m")
    assert not f.horizonte_permitido(msft, "corto_3m")
    assert not f.horizonte_permitido({"tipo": "accion"}, "corto_1m")  # sin `horizontes`
    assert f.horizonte_permitido(spy, "corto_3m")
    assert f.horizonte_permitido({**spy, "horizontes": ["largo_12m"]}, "corto_3m")
    assert f.moneda_simulacion({"moneda": "MXN"}) == "MXN"
    assert f.moneda_simulacion({}, walmex) == "MXN"
    assert f.moneda_simulacion({"tasa_anual_pct": 6.2}) == "MXN"
    assert f.moneda_simulacion({}) == "USD"
    assert f.texto_sesgo({"nota_sesgo": None}, {}) == f.NOTA_SESGO_PREDETERMINADA
    assert f.texto_sesgo({"nota_sesgo": "x"}) == "x"
    assert "sesgo de supervivencia" in f.NOTA_SESGO_PREDETERMINADA
    assert f.instrumento_disponible(spy) and not f.instrumento_disponible({"disponible": False})
    assert f.perfiles_catalogo(INSTRUMENTOS + ACCIONES + [{"perfil_riesgo": "raro"}]) == [
        "conservador",
        "moderado-conservador",
        "moderado",
        "agresivo",
        "raro",
    ]
    assert "WALMEX" in f.etiqueta_simulacion({"instrumento": "WALMEX", "moneda": "MXN"})
    assert "MXN" in f.etiqueta_simulacion({"instrumento": "WALMEX", "moneda": "MXN"})


def test_kmeans_vigente_y_tablas() -> None:
    m = metricas_nuevas()
    km, nuevo = f.kmeans_vigente(m)
    assert nuevo and km["k_elegido"] == 3 and len(km["asignacion"]) == 2
    assert km["k_optimo_metricas"] == 6
    viejo, es_nuevo = f.kmeans_vigente({"kmeans": m["kmeans"]})
    assert not es_nuevo and viejo["k_elegido"] == 3
    assert f.normalizar_kmeans({"perfiles": {"SPY": "moderado"}})["asignacion"] == [
        {"instrumento": "SPY", "perfil": "moderado"}
    ]
    assert f.perfiles_asignacion(km["asignacion"]) == list(f.ORDEN_PERFILES)
    assert f.tabla_acciones_validacion({}).empty and f.tabla_acciones_test({}).empty
    assert f.lectura_acciones({}) == []
    assert f.notas_texto("a") == ["a"] and f.notas_texto(None) == []


def test_paleta_de_seis_perfiles() -> None:
    estilos = {p: g.estilo_perfil(p) for p in f.ORDEN_PERFILES}
    assert len({e[0] for e in estilos.values()}) == 6  # colores distintos
    assert len({e[1] for e in estilos.values()}) == 6  # formas distintas
    assert g.estilo_perfil("nuevo perfil") == g.estilo_perfil("nuevo perfil")  # estable
    km, _ = f.kmeans_vigente(metricas_nuevas())
    fig = g.composicion_perfiles(km["asignacion"], ["NVDA", "SPY"])
    assert [t.name for t in fig.data] == [f.nombre_perfil(p) for p in f.ORDEN_PERFILES]
    mapa = g.mapa_riesgo(INSTRUMENTOS + ACCIONES)
    assert [t.name for t in mapa.data] == [
        "Perfil conservador",
        "Perfil moderado-conservador",
        "Perfil moderado",
        "Perfil agresivo",
    ]


def test_mapa_riesgo_no_recorta_la_etiqueta_mas_alta() -> None:
    mapa = g.mapa_riesgo(INSTRUMENTOS + ACCIONES)
    y_max = max(a["rendimiento_anual"] for a in INSTRUMENTOS + ACCIONES) * 100
    assert mapa.layout.yaxis.range[1] >= y_max + 3
    assert all(t.cliponaxis is False for t in mapa.data)
