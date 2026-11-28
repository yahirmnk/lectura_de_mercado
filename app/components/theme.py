"""Componentes visuales reutilizables del tema de ProyectaIA."""

from pathlib import Path

import plotly.graph_objects as go
import streamlit as st

COLORES = {
    "fondo": "#07090D",
    "panel": "#0F141B",
    "borde": "#1F2A37",
    "texto": "#E6EDF3",
    "tenue": "#7D8B99",
    "sube": "#00E5A0",
    "baja": "#FF4D6A",
    "acento": "#22D3EE",
    "aviso": "#F5B841",
}

AVISO_LEGAL = "Herramienta educativa. No constituye asesoría financiera."

_CSS = Path(__file__).resolve().parent.parent / "styles" / "theme.css"


def cargar_tema() -> None:
    """Inyecta el CSS del tema. Llamar al inicio de cada página."""
    st.markdown(f"<style>{_CSS.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)


def encabezado(subtitulo: str) -> None:
    """Logotipo de texto, subtítulo e indicador de estado."""
    st.markdown(
        f"""<div class="pa-brand"><span class="pa-logo">PROYECTA·IA</span>
        <span class="pa-live">EN LÍNEA</span></div>
        <div class="pa-sub">{subtitulo}</div>""",
        unsafe_allow_html=True,
    )


def ticker(items: list[tuple[str, float, float]]) -> None:
    """Cinta animada de precios. items = [(símbolo, precio, cambio_%)]."""
    partes = []
    for simbolo, precio, cambio in items:
        clase, flecha = ("pa-up", "▲") if cambio >= 0 else ("pa-down", "▼")
        partes.append(
            f'<span class="pa-ticker-item"><b>{simbolo}</b>{precio:,.2f} '
            f'<span class="{clase}">{flecha} {cambio:+.2f}%</span></span>'
        )
    pista = "".join(partes) * 2  # duplicado para que el desplazamiento sea continuo
    st.markdown(
        f'<div class="pa-ticker"><div class="pa-ticker-track">{pista}</div></div>',
        unsafe_allow_html=True,
    )


def kpi(etiqueta: str, valor: str, delta: str = "", positivo: bool | None = None) -> None:
    """Tarjeta de indicador. positivo=None → delta en color de acento."""
    clase = "pa-accent" if positivo is None else ("pa-up" if positivo else "pa-down")
    st.markdown(
        f"""<div class="pa-card"><div class="pa-kpi-label">{etiqueta}</div>
        <div class="pa-kpi-value">{valor}</div>
        <div class="pa-kpi-delta {clase}">{delta}</div></div>""",
        unsafe_allow_html=True,
    )


def seccion(titulo: str) -> None:
    """Título de sección estilo terminal."""
    st.markdown(f'<div class="pa-section">// {titulo}</div>', unsafe_allow_html=True)


def aviso() -> None:
    """Aviso legal al pie de la página."""
    st.markdown(f'<div class="pa-disclaimer">⚠ {AVISO_LEGAL}</div>', unsafe_allow_html=True)


def estilo_figura(fig: go.Figure, alto: int = 420) -> go.Figure:
    """Aplica la paleta del tema a una figura de Plotly."""
    fig.update_layout(
        template="plotly_dark",
        height=alto,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(15,20,27,0.6)",
        font=dict(family="JetBrains Mono, monospace", color=COLORES["texto"], size=12),
        margin=dict(l=10, r=10, t=30, b=10),
        legend=dict(orientation="h", y=1.08, x=0, bgcolor="rgba(0,0,0,0)"),
        hovermode="x unified",
    )
    fig.update_xaxes(gridcolor=COLORES["borde"], zeroline=False)
    fig.update_yaxes(gridcolor=COLORES["borde"], zeroline=False)
    return fig
