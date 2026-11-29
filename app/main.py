"""Punto de entrada de la interfaz de ProyectaIA (Streamlit).

Define la navegación en orden de storytelling, carga el tema y muestra en la barra lateral
el estado del servicio. Todos los datos vienen de la API FastAPI (`API_URL`).
"""

import sys
from pathlib import Path

import streamlit as st

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.append(str(RAIZ))

from app.components.pagina import estado_api  # noqa: E402
from app.components.theme import AVISO_LEGAL, aviso_fijo, cargar_tema, insignia  # noqa: E402

PAGINAS = Path(__file__).resolve().parent / "pages"

st.set_page_config(
    page_title="ProyectaIA · Proyección de rendimientos",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)
cargar_tema()

navegacion = st.navigation(
    {
        "Historia": [
            st.Page(PAGINAS / "1_Inicio.py", title="Inicio", icon="🏠", url_path="inicio"),
            st.Page(PAGINAS / "2_Simulador.py", title="Simulador", icon="📈", url_path="simulador"),
            st.Page(
                PAGINAS / "3_Comparador.py", title="Comparador", icon="⚖️", url_path="comparador"
            ),
            st.Page(
                PAGINAS / "4_Asistente_IA.py", title="Asistente IA", icon="💬", url_path="asistente"
            ),
        ],
        "Para el jurado": [
            st.Page(
                PAGINAS / "6_Estrategia.py", title="Estrategia", icon="🛡️", url_path="estrategia"
            ),
            st.Page(PAGINAS / "5_Modelo.py", title="Modelo", icon="🧪", url_path="modelo"),
        ],
    }
)

with st.sidebar:
    salud = estado_api()
    st.markdown('<div class="pa-section">// Estado del servicio</div>', unsafe_allow_html=True)
    if salud is None:
        st.markdown(insignia("▼ API sin conexión", "baja"), unsafe_allow_html=True)
    else:
        modelo = (
            insignia(f"▲ Modelo {salud.get('version_modelo') or ''}".strip(), "sube")
            if salud.get("modelo_cargado")
            else insignia("▼ Modelo no cargado", "baja")
        )
        bd = (
            insignia("▲ BD conectada", "sube")
            if salud.get("bd_conectada")
            else insignia("▼ BD sin conexión", "aviso")
        )
        estrategia = ""
        if salud.get("estrategia_disponible") is not None:
            estrategia = (
                insignia("▲ Backtest listo", "sube")
                if salud.get("estrategia_disponible")
                else insignia("▼ Backtest no disponible", "aviso")
            )
        st.markdown(
            f"{insignia('▲ API en línea', 'sube')} {modelo} {bd} {estrategia}",
            unsafe_allow_html=True,
        )
    st.caption(AVISO_LEGAL)

aviso_fijo()
navegacion.run()
