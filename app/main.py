"""Punto de entrada de la interfaz de ProyectaIA (Streamlit).

Define la navegación en orden de storytelling, las preferencias (idioma ES/EN y modo
oscuro/claro), carga el tema y muestra en la barra lateral el estado del servicio. Todos los
datos vienen de la API FastAPI (`API_URL`).

Preferencias: viven en `st.session_state` (persisten al cambiar de página) y se reflejan en
la URL (`?idioma=en&tema=claro`) para sobrevivir a una recarga o compartir el enlace.
"""

import sys
from pathlib import Path

import streamlit as st

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.append(str(RAIZ))

from app.components.pagina import estado_api  # noqa: E402
from app.components.theme import (  # noqa: E402
    TEMA_PREDETERMINADO,
    aviso_fijo,
    aviso_legal,
    cargar_tema,
    insignia,
    titulo_lateral,
)
from app.i18n import IDIOMA_PREDETERMINADO, IDIOMAS, t  # noqa: E402

PAGINAS = Path(__file__).resolve().parent / "paginas"


def iniciar_preferencias() -> None:
    """Idioma y modo de la sesión; la primera vez se leen de la URL (?idioma=en&tema=claro)."""
    estado = st.session_state
    if "idioma" not in estado:
        pedido = str(st.query_params.get("idioma", IDIOMA_PREDETERMINADO)).lower()
        estado["idioma"] = pedido if pedido in IDIOMAS else IDIOMA_PREDETERMINADO
    elif estado["idioma"] not in IDIOMAS:
        estado["idioma"] = estado.get("_idioma_previo", IDIOMA_PREDETERMINADO)
    estado["_idioma_previo"] = estado["idioma"]
    if "tema_oscuro" not in estado:
        estado["tema_oscuro"] = str(st.query_params.get("tema", "")).lower() != "claro"
    estado["tema"] = "oscuro" if estado["tema_oscuro"] else "claro"


def sincronizar_url() -> None:
    """Refleja las preferencias en la URL (solo las que difieren del valor predeterminado)."""
    for clave, valor, predeterminado in (
        ("idioma", st.session_state["idioma"], IDIOMA_PREDETERMINADO),
        ("tema", st.session_state["tema"], TEMA_PREDETERMINADO),
    ):
        if valor == predeterminado:
            if clave in st.query_params:
                del st.query_params[clave]
        elif st.query_params.get(clave) != valor:
            st.query_params[clave] = valor


iniciar_preferencias()
st.set_page_config(
    page_title=t("app.titulo"),
    page_icon=":material/query_stats:",
    layout="wide",
    initial_sidebar_state="expanded",
)
cargar_tema()

# Carpeta `paginas/` (no `pages/`): con `pages/` junto a main.py Streamlit activa el modo
# multipágina antiguo y, al abrir una página por URL directa, mostraba "Page not found".
INICIO = st.Page(
    PAGINAS / "1_Inicio.py", title=t("nav.inicio"), icon=":material/home:", default=True
)


def _alias_inicio() -> None:
    """`/inicio` (oculta en el menú) redirige a la página de inicio, que vive en `/`."""
    st.switch_page(INICIO)


navegacion = st.navigation(
    {
        t("nav.historia"): [
            INICIO,
            st.Page(
                PAGINAS / "2_Simulador.py",
                title=t("nav.simulador"),
                icon=":material/show_chart:",
                url_path="simulador",
            ),
            st.Page(
                PAGINAS / "3_Comparador.py",
                title=t("nav.comparador"),
                icon=":material/compare_arrows:",
                url_path="comparador",
            ),
            st.Page(
                PAGINAS / "4_Asistente_IA.py",
                title=t("nav.asistente"),
                icon=":material/forum:",
                url_path="asistente",
            ),
        ],
        t("nav.jurado"): [
            st.Page(
                PAGINAS / "6_Estrategia.py",
                title=t("nav.estrategia"),
                icon=":material/shield:",
                url_path="estrategia",
            ),
            st.Page(
                PAGINAS / "5_Modelo.py",
                title=t("nav.modelo"),
                icon=":material/model_training:",
                url_path="modelo",
            ),
            st.Page(_alias_inicio, title=t("nav.inicio"), url_path="inicio", visibility="hidden"),
        ],
    }
)

with st.sidebar:
    titulo_lateral(t("lateral.preferencias"))
    col_idioma, col_tema = st.columns([1, 1.25], vertical_alignment="bottom")
    with col_idioma:
        st.segmented_control(
            t("lateral.idioma"),
            list(IDIOMAS),
            key="idioma",
            required=True,
            format_func=str.upper,
            persist_state="session",
        )
    with col_tema:
        st.toggle(t("lateral.modo_oscuro"), key="tema_oscuro", persist_state="session")

    salud = estado_api()
    titulo_lateral(t("lateral.estado"))
    if salud is None:
        insignias_estado = [insignia(t("estado.api_no"), "baja")]
    else:
        insignias_estado = [
            insignia(t("estado.api"), "sube"),
            insignia(t("estado.modelo", version=salud.get("version_modelo") or "").strip(), "sube")
            if salud.get("modelo_cargado")
            else insignia(t("estado.modelo_no"), "baja"),
            insignia(t("estado.bd"), "sube")
            if salud.get("bd_conectada")
            else insignia(t("estado.bd_no"), "aviso"),
        ]
        if salud.get("estrategia_disponible") is not None:
            insignias_estado.append(
                insignia(t("estado.backtest"), "sube")
                if salud.get("estrategia_disponible")
                else insignia(t("estado.backtest_no"), "aviso")
            )
    st.markdown(
        f'<div class="pa-badges pa-estado">{" ".join(insignias_estado)}</div>',
        unsafe_allow_html=True,
    )
    st.caption(aviso_legal())

sincronizar_url()
aviso_fijo()
navegacion.run()
