"""Pantalla principal de ProyectaIA.

VERSIÓN DEMO DEL TEMA: usa datos simulados para mostrar el diseño.
Se reemplazará por datos reales de la API FastAPI (ver agente frontend-dev).
"""

import sys
from pathlib import Path

import numpy as np
import plotly.graph_objects as go
import streamlit as st

sys.path.append(str(Path(__file__).resolve().parent.parent))

from app.components.theme import (  # noqa: E402
    COLORES,
    aviso,
    cargar_tema,
    encabezado,
    estilo_figura,
    kpi,
    seccion,
    ticker,
)

st.set_page_config(page_title="ProyectaIA", page_icon="📈", layout="wide")
cargar_tema()

# Parámetros ilustrativos (rendimiento y volatilidad anual). Solo para la demo visual.
INSTRUMENTOS_DEMO = {
    "S&P 500": (0.10, 0.17),
    "Nasdaq": (0.13, 0.24),
    "ETF VOO": (0.10, 0.17),
    "ETF QQQ": (0.14, 0.25),
    "CETES 28": (0.10, 0.005),
}
INFLACION_DEMO = 0.04

# --- Barra lateral: filtros del simulador ---
with st.sidebar:
    st.markdown('<div class="pa-section">// Simulador</div>', unsafe_allow_html=True)
    monto = st.number_input("Monto a invertir (MXN)", 1_000, 10_000_000, 10_000, step=1_000)
    plazo = st.slider("Plazo (años)", 1, 20, 5)
    instrumento = st.selectbox("Instrumento", list(INSTRUMENTOS_DEMO))
    st.markdown('<span class="pa-badge">DEMO · datos simulados</span>', unsafe_allow_html=True)

encabezado("Proyección probabilística de rendimientos con machine learning")

ticker(
    [
        ("S&P500", 6012.4, 0.82),
        ("NASDAQ", 19310.7, 1.15),
        ("VOO", 552.3, 0.79),
        ("QQQ", 512.9, 1.21),
        ("VIX", 15.4, -3.10),
        ("USD/MXN", 19.62, -0.25),
        ("CETES28", 7.25, 0.0),
    ]
)


# --- Simulación Monte Carlo (ilustrativa) ---
@st.cache_data
def simular(monto: float, plazo: int, mu: float, sigma: float, n: int = 3000) -> np.ndarray:
    """Trayectorias mensuales del valor de la inversión (movimiento browniano geométrico)."""
    rng = np.random.default_rng(42)
    pasos = plazo * 12
    dt = 1 / 12
    choques = rng.normal((mu - 0.5 * sigma**2) * dt, sigma * np.sqrt(dt), size=(n, pasos))
    return monto * np.exp(np.cumsum(choques, axis=1))


mu, sigma = INSTRUMENTOS_DEMO[instrumento]
trayectorias = simular(monto, plazo, mu, sigma)
finales = trayectorias[:, -1]
p10, p50, p90 = np.percentile(finales, [10, 50, 90])
prob_perdida = float((finales < monto).mean())
valor_inflacion = monto * (1 + INFLACION_DEMO) ** plazo

# --- KPIs ---
c1, c2, c3, c4 = st.columns(4)
with c1:
    kpi("Escenario central (P50)", f"${p50:,.0f}", f"{(p50 / monto - 1):+.1%} total", p50 >= monto)
with c2:
    kpi("Escenario malo (P10)", f"${p10:,.0f}", f"{(p10 / monto - 1):+.1%} total", p10 >= monto)
with c3:
    kpi("Escenario bueno (P90)", f"${p90:,.0f}", f"{(p90 / monto - 1):+.1%} total", True)
with c4:
    kpi("Prob. de perder dinero", f"{prob_perdida:.0%}", f"a {plazo} años", prob_perdida < 0.2)

# --- Abanico de escenarios ---
seccion(f"Abanico de escenarios · {instrumento} · {plazo} años")
meses = np.arange(1, plazo * 12 + 1) / 12
banda = np.percentile(trayectorias, [10, 25, 50, 75, 90], axis=0)

fig = go.Figure()
fig.add_trace(
    go.Scatter(x=meses, y=banda[4], line=dict(width=0), showlegend=False, hoverinfo="skip")
)
fig.add_trace(
    go.Scatter(
        x=meses,
        y=banda[0],
        fill="tonexty",
        fillcolor="rgba(34,211,238,0.10)",
        line=dict(width=0),
        name="P10 – P90",
    )
)
fig.add_trace(
    go.Scatter(x=meses, y=banda[3], line=dict(width=0), showlegend=False, hoverinfo="skip")
)
fig.add_trace(
    go.Scatter(
        x=meses,
        y=banda[1],
        fill="tonexty",
        fillcolor="rgba(0,229,160,0.18)",
        line=dict(width=0),
        name="P25 – P75",
    )
)
fig.add_trace(
    go.Scatter(
        x=meses, y=banda[2], line=dict(color=COLORES["sube"], width=2.5), name="Central (P50)"
    )
)
fig.add_hline(
    y=monto, line=dict(color=COLORES["tenue"], dash="dot"), annotation_text="Monto inicial"
)
fig.add_trace(
    go.Scatter(
        x=meses,
        y=monto * (1 + INFLACION_DEMO) ** meses,
        line=dict(color=COLORES["aviso"], dash="dash", width=1.5),
        name="Inflación",
    )
)
fig.update_xaxes(title="Años")
fig.update_yaxes(title="Valor (MXN)", tickprefix="$", tickformat=",.0f")
st.plotly_chart(estilo_figura(fig, 460), width="stretch")

# --- Comparativa contra inflación ---
seccion("¿Le gana a la inflación?")
col_a, col_b = st.columns([2, 1])
with col_a:
    nombres = list(INSTRUMENTOS_DEMO)
    centrales = [
        float(np.percentile(simular(monto, plazo, *INSTRUMENTOS_DEMO[n])[:, -1], 50))
        for n in nombres
    ]
    colores = [COLORES["sube"] if v > valor_inflacion else COLORES["baja"] for v in centrales]
    barras = go.Figure(go.Bar(x=nombres, y=centrales, marker_color=colores, name="P50"))
    barras.add_hline(
        y=valor_inflacion,
        line=dict(color=COLORES["aviso"], dash="dash"),
        annotation_text="Mismo poder de compra",
    )
    barras.update_yaxes(tickprefix="$", tickformat=",.0f")
    st.plotly_chart(estilo_figura(barras, 340), width="stretch")
with col_b:
    kpi("Necesitas para no perder", f"${valor_inflacion:,.0f}", "solo para igualar la inflación")
    st.write("")
    gana = p50 > valor_inflacion
    kpi(
        "Escenario central vs inflación",
        "▲ Le gana" if gana else "▼ No le gana",
        f"{(p50 / valor_inflacion - 1):+.1%} real",
        gana,
    )

aviso()
