"""Inicio: el problema (el ahorro pierde contra la inflación), ticker y KPIs del mercado."""

from datetime import date

import streamlit as st

from app.components import api
from app.components.formato import (
    dinero,
    es_numero,
    fecha_texto,
    mes_anio,
    numero,
    pct,
    pct_flecha,
    poder_adquisitivo,
    simbolo_ticker,
)
from app.components.graficas import inflacion_vs_cetes, poder_compra
from app.components.pagina import ayuda_basica, cargar, es_basico, filtros_laterales, iniciar
from app.components.theme import grafica, kpi, nota, seccion, ticker
from app.i18n import t, traducir_api

iniciar(t("inicio.subtitulo"))
BASICO = es_basico()
ayuda_basica(t("basico.inicio.pasos"))

# --- Filtros ---
with st.sidebar:
    filtros_laterales(t("inicio.filtros"))
    anio_actual = date.today().year
    desde = st.slider(
        t("inicio.desde"),
        min_value=1995,
        max_value=anio_actual - 1,
        value=2015,
        key="inicio_desde",
        help=t("inicio.desde_ayuda"),
    )
    monto_ahorro = st.number_input(
        t("inicio.ahorro"),
        min_value=1_000,
        max_value=10_000_000,
        value=10_000,
        step=1_000,
        key="inicio_ahorro",
    )

mercado = cargar(api.mercado, desde)
ind = mercado.get("indicadores") or {}
cotizaciones = mercado.get("cotizaciones") or []

indices_ticker: list[str] = []
if not BASICO:  # el Modo básico no muestra la cinta de cotizaciones
    with st.sidebar:
        # Índices y ETFs fijos; las acciones (MSFT, NVDA, WALMEX.MX) solo si la API las cotiza.
        claves_ticker = ["^GSPC", "^IXIC", "SPY", "VOO", "QQQ", "^VIX"]
        claves_ticker += [
            c["clave"] for c in cotizaciones if c.get("clave") and c["clave"] not in claves_ticker
        ]
        indices_ticker = st.multiselect(
            t("inicio.ticker"),
            claves_ticker,
            default=claves_ticker,
            format_func=simbolo_ticker,
            key="inicio_ticker",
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
    items.append((t("inicio.inflacion_mx"), pct(ind["inflacion_anual"], 2), None))
if items:
    ticker(items)

# --- El problema ---
pi = ind.get("inflacion_anual")
real = ind.get("tasa_real")
st.markdown(f'<div class="pa-hero">{t("inicio.hero")}</div>', unsafe_allow_html=True)
st.markdown(f'<div class="pa-lead">{t("inicio.lead", pi=pct(pi, 1))}</div>', unsafe_allow_html=True)

# --- KPIs ---
seccion(t("inicio.indicadores", fecha=fecha_texto(mercado.get("fecha_datos"))))
indice_12m = {c["clave"]: c.get("rendimiento_12m") for c in cotizaciones}
c1, c2, c3, c4, c5 = st.columns(5)
with c1:
    kpi(
        t("inicio.kpi.inflacion"),
        pct(pi, 2),
        t("inicio.kpi.inflacion_delta", fecha=mes_anio(ind.get("inflacion_fecha"))),
        False,
    )
with c2:
    kpi(
        t("inicio.kpi.cetes"),
        f"{numero(ind.get('cetes28'))}%",
        t("inicio.kpi.cetes_delta", objetivo=numero(ind.get("tasa_objetivo"))),
    )
with c3:
    gana = es_numero(real) and real > 0
    kpi(
        t("inicio.kpi.real"),
        pct_flecha(real, 2),
        t("inicio.kpi.real_gana") if gana else t("inicio.kpi.real_pierde"),
        gana,
    )
with c4:
    r = indice_12m.get("^GSPC")
    kpi(t("inicio.kpi.sp"), pct_flecha(r), t("inicio.kpi.cambio_usd"), es_numero(r) and r >= 0)
with c5:
    r = indice_12m.get("^IXIC")
    kpi(t("inicio.kpi.nasdaq"), pct_flecha(r), t("inicio.kpi.cambio_usd"), es_numero(r) and r >= 0)

# --- Poder de compra ---
historia = mercado.get("historia") or []
seccion(t("inicio.poder", monto=dinero(monto_ahorro), desde=desde))
col_g, col_t = st.columns([2.2, 1], gap="medium")
pa = poder_adquisitivo(historia, float(monto_ahorro))
with col_g:
    if pa.empty:
        nota(t("inicio.sin_historia"), "aviso")
    else:
        grafica(poder_compra(pa, float(monto_ahorro)))
with col_t:
    if not pa.empty:
        colchon = float(pa["colchon_real"].iloc[-1])
        cetes_real = float(pa["cetes_real"].iloc[-1])
        perdida = colchon / monto_ahorro - 1
        kpi(
            t("inicio.kpi.guardado"),
            dinero(colchon),
            t("inicio.kpi.guardado_delta", perdida=pct(perdida, 1, signo=True)),
            False,
            ayuda=t("inicio.kpi.guardado_ayuda"),
        )
        rc = cetes_real / monto_ahorro - 1
        kpi(
            t("inicio.kpi.cetes_real"),
            dinero(cetes_real),
            t("inicio.kpi.cetes_real_delta", valor=pct_flecha(rc)),
            rc >= 0,
        )
        nota(t("inicio.nota_calculo"), "info")

if not BASICO:  # gráfica histórica detallada solo en Modo profesional
    seccion(t("inicio.inflacion_cetes"))
    grafica(inflacion_vs_cetes(historia))
    nota(t("inicio.nota_inflacion_cetes"), "info")

# --- Cómo funciona ---
seccion(t("inicio.como"))
p1, p2, p3 = st.columns(3, gap="medium")
for col, n, destino in (
    (p1, 1, "paginas/2_Simulador.py"),
    (p2, 2, "paginas/3_Comparador.py"),
    (p3, 3, "paginas/4_Asistente_IA.py"),
):
    with col:
        nota(t(f"inicio.paso{n}"), "info", t(f"inicio.paso{n}_t"), llenar=True)
        st.page_link(destino, label=t(f"inicio.paso{n}_l"), icon=":material/arrow_forward:")

if mercado.get("fuente"):
    st.caption(t("inicio.fuente", fuente=traducir_api(mercado.get("fuente", ""))))
