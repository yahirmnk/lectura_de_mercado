"""Tema visual de ProyectaIA: paletas oscura y clara, CSS y componentes reutilizables.

Identidad de marca: morado (color primario), rojo carmesí (solo logotipo y detalles) y negro
(fondo del modo oscuro). Los datos usan colores semánticos: verde = sube, rojo = baja (un
rojo distinto del de marca), ámbar = advertencia; siempre acompañados de ▲ ▼ o texto.

El modo activo vive en `st.session_state["tema"]` ("oscuro" | "claro"); `COLORES` y
`COLORES_PERFIL` son vistas que siempre devuelven la paleta del modo activo, así que las
figuras de Plotly toman los colores correctos sin pasar el modo a cada función.
"""

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from html import escape
from pathlib import Path
from typing import Any

import plotly.graph_objects as go
import streamlit as st

from app.i18n import idioma, t

TEMAS = ("oscuro", "claro")
TEMA_PREDETERMINADO = "oscuro"

PALETAS: dict[str, dict[str, str]] = {
    "oscuro": {
        "fondo": "#0A0A0F",
        "panel": "#13121B",
        "panel_2": "#1A1826",
        "borde": "#2A2739",
        "texto": "#ECEAF4",
        "tenue": "#9D99B3",
        "sube": "#2EE59D",
        "baja": "#FF6B5E",
        "acento": "#A78BFA",
        "primario": "#7C3AED",
        "info": "#38BDF8",
        "aviso": "#F5B841",
        "marca": "#E0245E",
        "sobre_primario": "#FFFFFF",
        "grafica_fondo": "rgba(19,18,27,0.55)",
        "rejilla": "#24222F",
    },
    "claro": {
        "fondo": "#F5F4FA",
        "panel": "#FFFFFF",
        "panel_2": "#FAF9FE",
        "borde": "#DCD8E8",
        "texto": "#16141F",
        "tenue": "#595569",
        "sube": "#047852",
        "baja": "#C42B1C",
        "acento": "#6D28D9",
        "primario": "#6D28D9",
        "info": "#0369A1",
        "aviso": "#9A5B00",
        "marca": "#B0124B",
        "sobre_primario": "#FFFFFF",
        "grafica_fondo": "rgba(255,255,255,0.7)",
        "rejilla": "#E6E3EF",
    },
}

# Perfiles de riesgo (K-Means), de menor a mayor riesgo; cada perfil también tiene una forma.
PERFILES_POR_TEMA: dict[str, dict[str, str]] = {
    "oscuro": {
        "conservador": "#38BDF8",
        "moderado-conservador": "#818CF8",
        "moderado": "#F5B841",
        "moderado-agresivo": "#FB923C",
        "agresivo": "#FF6B5E",
        "muy agresivo": "#E879F9",
    },
    "claro": {
        "conservador": "#0369A1",
        "moderado-conservador": "#4338CA",
        "moderado": "#9A5B00",
        "moderado-agresivo": "#C2410C",
        "agresivo": "#C42B1C",
        "muy agresivo": "#A21CAF",
    },
}
EXTRA_POR_TEMA: dict[str, tuple[str, ...]] = {
    "oscuro": ("#A3E635", "#F472B6", "#94A3B8", "#FDE047"),
    "claro": ("#4D7C0F", "#BE185D", "#475569", "#854D0E"),
}

_FORZADO: dict[str, str | None] = {"tema": None}
_CSS = Path(__file__).resolve().parent.parent / "styles" / "theme.css"


def _estado() -> Any:
    """`st.session_state` si hay una ejecución de Streamlit activa; si no, None."""
    from streamlit.runtime.scriptrunner import get_script_run_ctx

    return st.session_state if get_script_run_ctx() is not None else None


def tema() -> str:
    """Modo activo: 'oscuro' (predeterminado) o 'claro'."""
    if _FORZADO["tema"]:
        return _FORZADO["tema"]
    estado = _estado()
    valor = estado.get("tema", TEMA_PREDETERMINADO) if estado is not None else None
    return valor if valor in TEMAS else TEMA_PREDETERMINADO


@contextmanager
def con_tema(modo: str) -> Iterator[None]:
    """Fuerza un modo dentro del bloque (pruebas y funciones puras)."""
    previo = _FORZADO["tema"]
    _FORZADO["tema"] = modo
    try:
        yield
    finally:
        _FORZADO["tema"] = previo


def paleta(modo: str | None = None) -> dict[str, str]:
    """Paleta del modo pedido o del activo."""
    return PALETAS[modo or tema()]


class _Vista(Mapping[str, str]):
    """Diccionario de solo lectura que resuelve la paleta del modo activo en cada acceso."""

    def __init__(self, fuente: dict[str, dict[str, str]]) -> None:
        self._fuente = fuente

    def __getitem__(self, clave: str) -> str:
        return self._fuente[tema()][clave]

    def __iter__(self) -> Iterator[str]:
        return iter(self._fuente[tema()])

    def __len__(self) -> int:
        return len(self._fuente[tema()])


COLORES: Mapping[str, str] = _Vista(PALETAS)
COLORES_PERFIL: Mapping[str, str] = _Vista(PERFILES_POR_TEMA)


def paleta_extra() -> tuple[str, ...]:
    """Colores de reserva para perfiles desconocidos (modo activo)."""
    return EXTRA_POR_TEMA[tema()]


AVISO_LEGAL = "Herramienta educativa. No constituye asesoría financiera."


def aviso_legal() -> str:
    """Aviso legal en el idioma activo."""
    return t("comun.aviso_legal")


# --- Contraste WCAG ---


def _luminancia(hex_color: str) -> float:
    """Luminancia relativa WCAG 2.x de un color '#RRGGBB'."""
    h = hex_color.lstrip("#")
    canales = [int(h[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    lineal = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in canales]
    return 0.2126 * lineal[0] + 0.7152 * lineal[1] + 0.0722 * lineal[2]


def contraste(color_a: str, color_b: str) -> float:
    """Razón de contraste WCAG entre dos colores (1 a 21)."""
    a, b = sorted((_luminancia(color_a), _luminancia(color_b)), reverse=True)
    return (a + 0.05) / (b + 0.05)


# --- CSS ---


def css_variables(modo: str | None = None) -> str:
    """Bloque `:root { --pa-*: … }` con la paleta del modo."""
    p = paleta(modo)
    m = modo or tema()
    variables = {
        "--pa-bg": p["fondo"],
        "--pa-panel": p["panel"],
        "--pa-panel-2": p["panel_2"],
        "--pa-border": p["borde"],
        "--pa-text": p["texto"],
        "--pa-muted": p["tenue"],
        "--pa-up": p["sube"],
        "--pa-down": p["baja"],
        "--pa-accent": p["acento"],
        "--pa-primary": p["primario"],
        "--pa-on-primary": p["sobre_primario"],
        "--pa-info": p["info"],
        "--pa-warn": p["aviso"],
        "--pa-brand": p["marca"],
        "--pa-grid": p["rejilla"],
        # st.dataframe se dibuja en <canvas> con el tema base (oscuro) de config.toml: en modo
        # claro se invierte para que siga a la paleta (los ▲▼ y textos se conservan).
        "--pa-df-filter": "none" if m == "oscuro" else "invert(1) hue-rotate(180deg)",
        "--pa-scheme": "dark" if m == "oscuro" else "light",
        "--pa-overlay": "rgba(10,10,15,.94)" if m == "oscuro" else "rgba(255,255,255,.96)",
        "--pa-glow": "rgba(124,58,237,.16)" if m == "oscuro" else "rgba(109,40,217,.08)",
        "--pa-glow-2": "rgba(224,36,94,.08)" if m == "oscuro" else "rgba(176,18,75,.05)",
        "--pa-grid-line": "rgba(157,153,179,.045)" if m == "oscuro" else "rgba(89,85,105,.05)",
        "--pa-shadow": "0 1px 0 rgba(255,255,255,.04) inset, 0 8px 24px rgba(0,0,0,.35)"
        if m == "oscuro"
        else "0 1px 2px rgba(22,20,31,.06), 0 6px 18px rgba(22,20,31,.06)",
    }
    cuerpo = "".join(f"{k}:{v};" for k, v in variables.items())
    return f":root{{{cuerpo}color-scheme:{variables['--pa-scheme']};}}"


# Ajustes visuales del «Modo básico»: controles más grandes y texto más legible.
CSS_BASICO = """
.stApp .stButton > button, .stApp [data-testid="stFormSubmitButton"] > button {
  min-height: 3.1rem; font-size: 1.08rem; padding: 0.55rem 1.4rem; border-radius: 12px;
}
.stApp [data-testid="stWidgetLabel"] p { font-size: 1.05rem; font-weight: 600; }
.stApp input, .stApp [data-baseweb="select"] { font-size: 1.05rem; }
.stApp [data-testid="stPageLink"] a {
  font-size: 1.05rem; padding: 0.55rem 0.9rem; border: 1px solid var(--pa-primary);
  border-radius: 12px;
}
.pa-basico-banner {
  display: flex; align-items: center; gap: 0.6rem; padding: 0.55rem 0.9rem;
  border: 1px solid var(--pa-primary); border-radius: 12px; margin-bottom: 0.6rem;
  font-size: 0.98rem;
}
"""


def cargar_tema(basico: bool = False) -> None:
    """Inyecta las variables del modo activo y el CSS del tema (una vez por ejecución)."""
    extra = CSS_BASICO if basico else ""
    st.markdown(
        f"<style>{css_variables()}{_CSS.read_text(encoding='utf-8')}{extra}</style>",
        unsafe_allow_html=True,
    )


# --- Componentes ---


def logotipo() -> str:
    """HTML del logotipo de texto PROYECTA·IA (degradado rojo carmesí → morado)."""
    return '<span class="pa-logo">PROYECTA<span class="pa-logo-dot">·</span>IA</span>'


def encabezado(subtitulo: str, en_linea: bool | None = True) -> None:
    """Logotipo de texto, subtítulo e indicador de estado de la API.

    en_linea: True = "EN LÍNEA", False = "SIN CONEXIÓN", None = sin indicador.
    """
    if en_linea is None:
        estado = ""
    elif en_linea:
        estado = f'<span class="pa-live">{escape(t("comun.en_linea"))}</span>'
    else:
        estado = f'<span class="pa-live pa-offline">{escape(t("comun.sin_conexion"))}</span>'
    st.markdown(
        f"""<div class="pa-brand">{logotipo()}{estado}</div>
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
        f'<div class="pa-ticker" aria-label="{escape(t("comun.ticker"))}">'
        f'<div class="pa-ticker-track">{pista}</div></div>',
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


ICONOS_NOTA = {"info": "i", "aviso": "!", "sube": "▲", "baja": "▼"}


def nota(
    texto: str, tipo: str = "info", titulo: str = "", destacada: bool = False, llenar: bool = False
) -> None:
    """Panel de texto con borde de color. tipo: info | aviso | sube | baja.

    `destacada` agrega fondo tenue y borde completo (advertencias importantes); `llenar` hace
    que la nota ocupe el alto disponible de su columna (filas de notas a la misma altura).
    """
    if not texto and not titulo:
        return
    icono = ICONOS_NOTA.get(tipo, "i")
    cabecera = (
        f'<div class="pa-nota-titulo"><span class="pa-ico pa-ico-{tipo}" aria-hidden="true">'
        f"{icono}</span>{escape(titulo)}</div>"
        if titulo
        else ""
    )
    cuerpo = escape(texto).replace("\n", "<br>")
    st.markdown(
        f'<div class="pa-nota pa-nota-{tipo}{" pa-nota-destacada" if destacada else ""}'
        f'{" pa-llenar" if llenar else ""}"'
        f' role="note">{cabecera}<div>{cuerpo}</div></div>',
        unsafe_allow_html=True,
    )


def insignia(texto: str, tipo: str = "") -> str:
    """HTML de una insignia `.pa-badge` (tipo: '', 'sube', 'baja', 'acento', 'aviso')."""
    clase = f" pa-badge-{tipo}" if tipo else ""
    return f'<span class="pa-badge{clase}">{escape(texto)}</span>'


def insignias(*elementos: str) -> None:
    """Fila de insignias ya renderizadas con `insignia`."""
    st.markdown(
        f'<div class="pa-badges">{" ".join(e for e in elementos if e)}</div>',
        unsafe_allow_html=True,
    )


def error_api(mensaje: str) -> None:
    """Aviso amable cuando la API no responde (sin trazas)."""
    nota(mensaje, "aviso", t("comun.servicio_no_disponible"))


def seccion(titulo: str) -> None:
    """Título de sección estilo terminal."""
    st.markdown(f'<div class="pa-section">{escape(titulo)}</div>', unsafe_allow_html=True)


def titulo_lateral(titulo: str) -> None:
    """Título de grupo en la barra lateral."""
    st.markdown(f'<div class="pa-section pa-side">{escape(titulo)}</div>', unsafe_allow_html=True)


def aviso_fijo() -> None:
    """Aviso legal fijo en la parte inferior de la ventana: única copia, en todas las páginas."""
    st.markdown(
        f'<div class="pa-disclaimer-fijo" role="note">{escape(aviso_legal())}</div>',
        unsafe_allow_html=True,
    )


def nota_servicio_es(texto: str) -> str:
    """Agrega '(texto generado por el servicio, en español)' en inglés a textos de la API."""
    if not texto or idioma() == "es":
        return texto
    return f"{texto}\n{t('comun.texto_servicio_es')}"


# --- Plotly ---

MESES_CORTOS_ES = (
    "ene",
    "feb",
    "mar",
    "abr",
    "may",
    "jun",
    "jul",
    "ago",
    "sep",
    "oct",
    "nov",
    "dic",
)
MESES_ES = (
    "enero",
    "febrero",
    "marzo",
    "abril",
    "mayo",
    "junio",
    "julio",
    "agosto",
    "septiembre",
    "octubre",
    "noviembre",
    "diciembre",
)
DIAS_ES = ("domingo", "lunes", "martes", "miércoles", "jueves", "viernes", "sábado")


def config_plotly() -> dict[str, Any]:
    """Configuración de Plotly: sin logotipo y con el idioma (meses) y separadores activos."""
    config: dict[str, Any] = {"displaylogo": False, "responsive": True}
    if idioma() == "es":
        config["locale"] = "es-mx"
        config["locales"] = {
            "es-mx": {
                "dictionary": {},
                "format": {
                    "days": list(DIAS_ES),
                    "shortDays": [d[:3] for d in DIAS_ES],
                    "months": list(MESES_ES),
                    "shortMonths": list(MESES_CORTOS_ES),
                    "date": "%d/%m/%Y",
                    "decimal": ".",
                    "thousands": ",",
                },
            }
        }
    return config


def formato_fecha_plotly(con_dia: bool = False) -> str:
    """Formato d3 de fecha según idioma: '27 nov 2026' / 'Nov 27, 2026' (o mes y año)."""
    if idioma() == "es":
        return "%d %b %Y" if con_dia else "%b %Y"
    return "%b %d, %Y" if con_dia else "%b %Y"


def estilo_figura(fig: go.Figure, alto: int = 420) -> go.Figure:
    """Aplica la paleta del modo activo a una figura de Plotly (fondo transparente)."""
    p = paleta()
    oscuro = tema() == "oscuro"
    fig.update_layout(
        template="plotly_dark" if oscuro else "plotly_white",
        height=alto,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor=p["grafica_fondo"],
        font=dict(family="JetBrains Mono, ui-monospace, monospace", color=p["texto"], size=12),
        margin=dict(l=10, r=10, t=36, b=10),
        legend=dict(
            orientation="h",
            y=1.02,
            yanchor="bottom",
            x=0,
            bgcolor="rgba(0,0,0,0)",
            font=dict(color=p["texto"], size=11),
        ),
        hovermode="x unified",
        hoverlabel=dict(
            bgcolor=p["panel"],
            bordercolor=p["borde"],
            font=dict(color=p["texto"], family="JetBrains Mono, monospace"),
        ),
        separators=".,",
    )
    fig.update_xaxes(
        gridcolor=p["rejilla"],
        zeroline=False,
        linecolor=p["borde"],
        tickfont=dict(color=p["tenue"]),
        title_font=dict(color=p["tenue"]),
    )
    fig.update_yaxes(
        gridcolor=p["rejilla"],
        zeroline=False,
        linecolor=p["borde"],
        tickfont=dict(color=p["tenue"]),
        title_font=dict(color=p["tenue"]),
    )
    return fig


def grafica(fig: go.Figure, key: str | None = None) -> None:
    """Muestra una figura con el tema propio (sin el tema de Streamlit) y ancho completo."""
    st.plotly_chart(fig, width="stretch", theme=None, config=config_plotly(), key=key)
