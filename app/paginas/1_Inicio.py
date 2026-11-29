"""Inicio: el problema (el ahorro pierde contra la inflación), ticker y KPIs del mercado."""

from datetime import date

import streamlit as st

from app.components import api
from app.components.formato import (
    dinero,
    es_numero,
    numero,
    pct,
    pct_flecha,
    poder_adquisitivo,
    simbolo_ticker,
)
from app.components.graficas import inflacion_vs_cetes, poder_compra
from app.components.pagina import cargar, iniciar
from app.components.theme import aviso, kpi, nota, seccion, ticker

iniciar("Proyección probabilística de rendimientos con machine learning · Puebla, México")

# --- Filtros ---
with st.sidebar:
    st.markdown('<div class="pa-section">// Filtros · Inicio</div>', unsafe_allow_html=True)
    anio_actual = date.today().year
    desde = st.slider(
        "Año en que empezaste a ahorrar",
        min_value=1995,
        max_value=anio_actual - 1,
        value=2015,
        help="Define el inicio de las gráficas históricas.",
    )
    monto_ahorro = st.number_input(
        "Ahorro inicial (MXN)", min_value=1_000, max_value=10_000_000, value=10_000, step=1_000
    )

mercado = cargar(api.mercado, desde)
ind = mercado.get("indicadores") or {}
cotizaciones = mercado.get("cotizaciones") or []

with st.sidebar:
    # Índices y ETFs fijos; las acciones (MSFT, NVDA, WALMEX.MX) solo si la API las cotiza.
    claves_ticker = ["^GSPC", "^IXIC", "SPY", "VOO", "QQQ", "^VIX"]
    claves_ticker += [
        c["clave"] for c in cotizaciones if c.get("clave") and c["clave"] not in claves_ticker
    ]
    indices_ticker = st.multiselect(
        "Instrumentos en el ticker",
        claves_ticker,
        default=claves_ticker,
        format_func=simbolo_ticker,
    )

# --- Ticker ---
items: list[tuple[str, float | str, float | None]] = []
for c in cotizaciones:
    if c["clave"] in indices_ticker:
        cambio = c.get("cambio_1d")
        items.append((c["etiqueta"], c["ultimo"], cambio * 100 if es_numero(cambio) else None))
if es_numero(ind.get("tipo_cambio")):
    cambio_fix = ind.get("tipo_cambio_cambio_1d")
    items.append(
        (
            "USD/MXN",
            ind["tipo_cambio"],
            cambio_fix * 100 if es_numero(cambio_fix) else None,
        )
    )
if es_numero(ind.get("cetes28")):
    items.append(("CETES28", f"{ind['cetes28']:.2f}%", None))
if es_numero(ind.get("inflacion_anual")):
    items.append(("INFLACIÓN MX", pct(ind["inflacion_anual"], 2), None))
if items:
    ticker(items)

# --- El problema ---
pi = ind.get("inflacion_anual")
real = ind.get("tasa_real")
st.markdown(
    '<div class="pa-hero">Tu ahorro <em>▼ pierde valor</em> si solo lo guardas.</div>',
    unsafe_allow_html=True,
)
st.markdown(
    f"""<div class="pa-lead">En México los precios suben <b>{pct(pi, 1)}</b> al año
    (inflación anual del INPC). Si guardas tu dinero sin rendimiento, cada año compras menos
    con él. Invertir puede proteger tu ahorro, pero todo rendimiento viene con
    <b>incertidumbre</b>: ProyectaIA no promete una cifra, te muestra <b>escenarios</b>
    (pesimista, central y optimista) y la probabilidad de perder.</div>""",
    unsafe_allow_html=True,
)

# --- KPIs ---
seccion(f"Indicadores vigentes · datos al {mercado.get('fecha_datos') or '—'}")
indice_12m = {c["clave"]: c.get("rendimiento_12m") for c in cotizaciones}
c1, c2, c3, c4, c5 = st.columns(5)
with c1:
    kpi(
        "Inflación anual México",
        pct(pi, 2),
        f"▲ precios suben · INPC {(ind.get('inflacion_fecha') or '')[:7]}",
        False,
    )
with c2:
    kpi(
        "CETES 28 días",
        f"{numero(ind.get('cetes28'))}%",
        f"tasa nominal anual · objetivo {numero(ind.get('tasa_objetivo'))}%",
    )
with c3:
    gana = es_numero(real) and real > 0
    kpi(
        "Tasa real CETES",
        pct_flecha(real, 2),
        "▲ le gana a la inflación" if gana else "▼ no le gana a la inflación",
        gana,
    )
with c4:
    r = indice_12m.get("^GSPC")
    kpi("S&P 500 · 12 meses", pct_flecha(r), "cambio de precio en USD", es_numero(r) and r >= 0)
with c5:
    r = indice_12m.get("^IXIC")
    kpi("Nasdaq · 12 meses", pct_flecha(r), "cambio de precio en USD", es_numero(r) and r >= 0)

# --- Poder de compra ---
historia = mercado.get("historia") or []
seccion(f"¿Qué pasó con {dinero(monto_ahorro)} ahorrados desde {desde}?")
col_g, col_t = st.columns([2.2, 1])
pa = poder_adquisitivo(historia, float(monto_ahorro))
with col_g:
    if pa.empty:
        nota("No hay historia de inflación disponible para el periodo elegido.", "aviso")
    else:
        st.plotly_chart(poder_compra(pa, float(monto_ahorro)), width="stretch")
with col_t:
    if not pa.empty:
        colchon = float(pa["colchon_real"].iloc[-1])
        cetes_real = float(pa["cetes_real"].iloc[-1])
        perdida = colchon / monto_ahorro - 1
        kpi(
            "Guardado sin rendimiento",
            dinero(colchon),
            f"▼ {pct(perdida, 1, signo=True)} de poder de compra",
            False,
            ayuda="Lo que hoy compra tu ahorro inicial, medido en pesos de aquel año.",
        )
        st.write("")
        rc = cetes_real / monto_ahorro - 1
        kpi(
            "Reinvertido en CETES 28",
            dinero(cetes_real),
            f"{pct_flecha(rc)} real (descontando inflación)",
            rc >= 0,
        )
        st.write("")
        nota(
            "Cálculo con el INPC nacional (Puebla usa la misma referencia) y la tasa de CETES 28 "
            "de cada mes reinvertida, sin impuestos. Valores en pesos del año inicial.",
            "info",
        )

seccion("Inflación vs CETES 28 en el tiempo")
st.plotly_chart(inflacion_vs_cetes(historia), width="stretch")
nota(
    "Cuando la línea de CETES (cian, discontinua) está por encima de la inflación (ámbar, "
    "continua), el ahorro en CETES gana poder de compra; cuando está por debajo, lo pierde.",
    "info",
)

# --- Cómo funciona ---
seccion("¿Cómo te ayuda ProyectaIA?")
p1, p2, p3 = st.columns(3)
with p1:
    nota(
        "Elige monto, plazo e instrumento. Un modelo de machine learning (regresión "
        "cuantílica) estima escenarios P10 / P50 / P90 y un Monte Carlo los proyecta en el "
        "tiempo.",
        "info",
        "1 · Simula",
    )
    st.page_link("paginas/2_Simulador.py", label="Ir al simulador →", icon="📈")
with p2:
    nota(
        "Pon varios instrumentos lado a lado y ubícalos en el mapa riesgo-rendimiento con "
        "perfiles obtenidos por K-Means.",
        "info",
        "2 · Compara",
    )
    st.page_link("paginas/3_Comparador.py", label="Ir al comparador →", icon="⚖️")
with p3:
    nota(
        "Recibe una explicación en lenguaje sencillo de tu resultado y consulta cómo se "
        "evaluó el modelo.",
        "info",
        "3 · Entiende",
    )
    st.page_link("paginas/4_Asistente_IA.py", label="Ir al asistente →", icon="💬")

st.caption(f"Fuente: {mercado.get('fuente', '')}.")
aviso()
