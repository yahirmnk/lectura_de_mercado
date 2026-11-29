"""Componentes visuales reutilizables del tema de ProyectaIA."""

from html import escape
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

# Paleta de perfiles de riesgo (K-Means), de menor a mayor riesgo. Extensible: los perfiles
# desconocidos toman colores de PALETA_EXTRA en orden. Cada perfil también tiene una forma.
COLORES_PERFIL = {
    "conservador": COLORES["acento"],
    "moderado-conservador": "#60A5FA",
    "moderado": COLORES["aviso"],
    "moderado-agresivo": "#FB923C",
    "agresivo": COLORES["baja"],
    "muy agresivo": "#C084FC",
}
PALETA_EXTRA = ("#A3E635", "#F472B6", "#94A3B8", "#FDE047")

AVISO_LEGAL = "Herramienta educativa. No constituye asesoría financiera."

_CSS = Path(__file__).resolve().parent.parent / "styles" / "theme.css"


def cargar_tema() -> None:
    """Inyecta el CSS del tema. Llamar al inicio de cada página."""
    st.markdown(f"<style>{_CSS.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)


def encabezado(subtitulo: str, en_linea: bool | None = True) -> None:
    """Logotipo de texto, subtítulo e indicador de estado de la API.

    en_linea: True = "EN LÍNEA", False = "SIN CONEXIÓN", None = sin indicador.
    """
    if en_linea is None:
        estado = ""
    elif en_linea:
        estado = '<span class="pa-live">EN LÍNEA</span>'
    else:
        estado = '<span class="pa-live pa-offline">SIN CONEXIÓN</span>'
    st.markdown(
        f"""<div class="pa-brand"><span class="pa-logo">PROYECTA·IA</span>{estado}</div>
        <div class="pa-sub">{escape(subtitulo)}</div>""",
        unsafe_allow_html=True,
    )


def ticker(items: list[tuple[str, float | str, float | None]]) -> None:
    """Cinta animada. items = [(símbolo, valor, cambio_%)]; valor puede ser texto ya
    formateado y cambio None para no mostrar variación."""
    partes = []
    for simbolo, valor, cambio in items:
        texto = valor if isinstance(valor, str) else f"{valor:,.2f}"
        variacion = ""
        if cambio is not None:
            if cambio > 0:
                clase, flecha = "pa-up", "▲"
            elif cambio < 0:
                clase, flecha = "pa-down", "▼"
            else:
                clase, flecha = "pa-muted", "■"
            variacion = f' <span class="{clase}">{flecha} {cambio:+.2f}%</span>'
        partes.append(
            f'<span class="pa-ticker-item"><b>{escape(simbolo)}</b>'
            f"{escape(texto)}{variacion}</span>"
        )
    pista = "".join(partes) * 2  # duplicado para que el desplazamiento sea continuo
    st.markdown(
        f'<div class="pa-ticker"><div class="pa-ticker-track">{pista}</div></div>',
        unsafe_allow_html=True,
    )


def kpi(
    etiqueta: str,
    valor: str,
    delta: str = "",
    positivo: bool | None = None,
    ayuda: str = "",
) -> None:
    """Tarjeta de indicador. positivo=None → delta en color de acento.

    El delta debe incluir ▲/▼ o texto: el color nunca es la única señal.
    """
    clase = "pa-accent" if positivo is None else ("pa-up" if positivo else "pa-down")
    titulo = f' title="{escape(ayuda)}"' if ayuda else ""
    st.markdown(
        f"""<div class="pa-card pa-kpi"{titulo}><div class="pa-kpi-label">{escape(etiqueta)}</div>
        <div class="pa-kpi-value">{escape(valor)}</div>
        <div class="pa-kpi-delta {clase}">{escape(delta)}</div></div>""",
        unsafe_allow_html=True,
    )


def nota(texto: str, tipo: str = "info", titulo: str = "", destacada: bool = False) -> None:
    """Panel de texto con borde de color. tipo: info | aviso | sube | baja.

    `destacada` agrega fondo tenue y borde completo (advertencias importantes).
    """
    icono = {"info": "ⓘ", "aviso": "⚠", "sube": "▲", "baja": "▼"}.get(tipo, "ⓘ")
    cabecera = f'<div class="pa-nota-titulo">{icono} {escape(titulo)}</div>' if titulo else ""
    cuerpo = escape(texto).replace("\n", "<br>")
    st.markdown(
        f'<div class="pa-nota pa-nota-{tipo}{" pa-nota-destacada" if destacada else ""}"'
        f' role="note">{cabecera}<div>{cuerpo}</div></div>',
        unsafe_allow_html=True,
    )


def insignia(texto: str, tipo: str = "") -> str:
    """HTML de una insignia `.pa-badge` (tipo: '', 'sube', 'baja', 'acento', 'aviso')."""
    clase = f" pa-badge-{tipo}" if tipo else ""
    return f'<span class="pa-badge{clase}">{escape(texto)}</span>'


def error_api(mensaje: str) -> None:
    """Aviso amable cuando la API no responde (sin trazas)."""
    nota(mensaje, "aviso", "Servicio no disponible")


def seccion(titulo: str) -> None:
    """Título de sección estilo terminal."""
    st.markdown(f'<div class="pa-section">// {titulo}</div>', unsafe_allow_html=True)


def aviso() -> None:
    """Aviso legal al pie de la página."""
    st.markdown(f'<div class="pa-disclaimer">⚠ {AVISO_LEGAL}</div>', unsafe_allow_html=True)


def aviso_fijo() -> None:
    """Aviso legal fijo en la parte inferior de la ventana (visible en todas las páginas)."""
    st.markdown(
        f'<div class="pa-disclaimer-fijo" role="note">⚠ {AVISO_LEGAL}</div>',
        unsafe_allow_html=True,
    )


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
