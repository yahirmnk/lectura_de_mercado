"""Estrategia: backtest histórico de la señal P10 contra comprar y mantener y CETES.

Muestra la regla, la curva de capital, las métricas por periodo y una lectura honesta
generada desde los números de GET /estrategia/backtest (ADR-008). Si el backtest aún no
existe (503/404) o la combinación no es válida (422), lo explica sin trazas.
"""

import streamlit as st

from app.components import api
from app.components.estrategia import (
    ACTIVOS_PREDETERMINADOS,
    MONEDAS,
    PERIODOS,
    curva_capital,
    curva_df,
    episodios_fuera,
    es_filtro_estres,
    etiqueta_periodo,
    horizonte_texto,
    lectura_periodo,
    nombre_activo,
    nombre_periodo,
    periodos_seleccionados,
    rejilla_df,
    rejilla_figura,
    tabla_metricas,
    texto_episodio,
    veredicto,
)
from app.components.formato import fecha_texto, markdown_seguro, numero, pct
from app.components.pagina import detener_con_error, filtros_laterales, iniciar
from app.components.theme import (
    aviso,
    grafica,
    insignia,
    insignias,
    kpi,
    nota,
    nota_servicio_es,
    seccion,
)
from app.i18n import t

VEREDICTO_KPI = {
    "empata": ("est.ver.empata", None),
    "gana": ("est.ver.gana", True),
    "pierde": ("est.ver.pierde", False),
    "sin datos": ("est.ver.sin", None),
}


def no_disponible(mensaje: str, titulo: str | None = None) -> None:
    """Nota amable cuando no hay backtest, el aviso legal y detiene la página."""
    nota(mensaje, "aviso", titulo or t("est.no_disp_t"))
    aviso()
    st.stop()


salud = iniciar(t("est.subtitulo"))

# --- Filtros ---
with st.sidebar:
    filtros_laterales(t("est.filtros"))
    activos = st.session_state.get("_activos_estrategia") or list(ACTIVOS_PREDETERMINADOS)
    ticker = st.selectbox(
        t("est.activo"), activos, format_func=nombre_activo, key="estrategia_activo"
    )
    moneda = st.radio(
        t("est.moneda"),
        list(MONEDAS),
        horizontal=True,
        key="estrategia_moneda",
        help=t("est.moneda_ayuda"),
    )
    periodo = st.radio(
        t("est.periodo"),
        list(PERIODOS),
        format_func=etiqueta_periodo,
        key="estrategia_periodo",
    )

if salud is not None and salud.get("estrategia_disponible") is False:
    no_disponible(t("api.backtest_no"))

try:
    datos = api.backtest_estrategia(ticker, moneda)
except api.ErrorAPI as exc:
    if exc.codigo in api.CODIGOS_BACKTEST_NO_DISPONIBLE:
        no_disponible(t("api.backtest_no"))
    if exc.codigo == 422:
        no_disponible(t("est.combinacion", msg=exc.mensaje), t("est.combinacion_t"))
    detener_con_error(exc.mensaje)
    raise  # inalcanzable: st.stop() interrumpe la ejecución

if datos.get("activos") and list(datos["activos"]) != activos:
    st.session_state["_activos_estrategia"] = list(datos["activos"])

eleccion = datos.get("eleccion") or {}
metricas = datos.get("metricas") or {}
curvas = datos.get("curvas") or {}
umbral = eleccion.get("umbral")
horizonte = horizonte_texto(eleccion.get("horizonte"))
umbral_txt = pct(umbral, 1, signo=True)
periodos = periodos_seleccionados(periodo)
principal = "test" if "test" in periodos else "validacion"
m_principal = metricas.get(principal) or {}
curva_principal = curva_df(curvas.get(principal))
activo = nombre_activo(datos.get("ticker") or ticker)
moneda_datos = datos.get("moneda") or moneda

insignias(
    insignia(f"{activo} · {moneda_datos}", "acento"),
    insignia(t("est.b.regla", h=horizonte, u=umbral_txt), "sube"),
    insignia(t("est.b.fuera")),
    insignia(t("est.b.umbral"), "aviso"),
    insignia(t("est.b.version", v=datos.get("version") or "—")),
)

# --- La regla ---
seccion(t("est.regla_t"))
nota(t("est.regla", h=horizonte, activo=activo, u=umbral_txt), "info", t("est.regla_t2"))
if moneda_datos == "USD":
    nota(t("est.usd"), "aviso", t("est.usd_t"))

# --- KPIs ---
seccion(t("est.indicadores", p=nombre_periodo(principal)))
e = m_principal.get("estrategia") or {}
b = m_principal.get("comprar_mantener") or {}
v = veredicto(m_principal)
episodios = episodios_fuera(curva_principal)
k1, k2, k3, k4 = st.columns(4)
with k1:
    clave_v, positivo_v = VEREDICTO_KPI[v]
    kpi(
        t("est.kpi.vs", p=nombre_periodo(principal).lower()),
        t(clave_v),
        t(
            "est.kpi.vs_delta",
            a=pct(e.get("rendimiento_anualizado"), 2, signo=True),
            b=pct(b.get("rendimiento_anualizado"), 2, signo=True),
        ),
        positivo_v,
    )
with k2:
    se, sb = e.get("sharpe"), b.get("sharpe")
    juicio = t(
        "est.kpi.igual"
        if v == "empata"
        else ("est.kpi.mayor" if (se or 0) > (sb or 0) else "est.kpi.menor")
    )
    kpi(
        t("est.kpi.sharpe"),
        numero(se),
        t("est.kpi.ref", j=juicio, v=numero(sb)),
        None if v == "empata" else (se or 0) > (sb or 0),
    )
with k3:
    ce, cb = e.get("caida_maxima"), b.get("caida_maxima")
    mejor_caida = None
    if isinstance(ce, int | float) and isinstance(cb, int | float) and abs(ce - cb) > 1e-6:
        mejor_caida = ce > cb
    juicio_caida = t(
        "est.kpi.igual"
        if mejor_caida is None
        else ("est.kpi.menor_caida" if mejor_caida else "est.kpi.mayor_caida")
    )
    kpi(
        t("est.kpi.caida"),
        pct(ce, 1),
        t("est.kpi.ref", j=juicio_caida, v=pct(cb, 1)),
        mejor_caida,
    )
with k4:
    meses_fuera = sum(ep["meses"] for ep in episodios)
    kpi(
        t("est.kpi.salidas"),
        f"{len(episodios)}",
        t("est.kpi.salidas_delta", m=meses_fuera, o=numero(e.get("operaciones"), 0)),
        None,
        ayuda="; ".join(texto_episodio(ep) for ep in episodios) or t("est.kpi.nunca"),
    )

# --- Lectura honesta ---
seccion(t("est.lectura_t"))
for p in periodos:
    texto, tipo = lectura_periodo(
        nombre_periodo(p), metricas.get(p), curva_df(curvas.get(p)), p == "validacion"
    )
    nota(texto, tipo, t("est.lectura_tit", p=nombre_periodo(p), activo=activo, moneda=moneda_datos))
if es_filtro_estres(datos):
    nota(t("est.clave_filtro"), "sube", t("est.clave_t"), destacada=True)
else:
    nota(t("est.clave_timing"), "aviso", t("est.clave_t"), destacada=True)
if datos.get("conclusion"):
    nota(nota_servicio_es(datos["conclusion"]), "info", t("est.conclusion_t"))

# --- Curva de capital ---
seccion(t("est.curva_t", p=etiqueta_periodo(periodo)))
grafica(
    curva_capital(curvas, periodos, moneda_datos),
    key=f"curva_{ticker}_{moneda}_{periodo}",
)
st.caption(t("est.curva_pie") + (t("est.curva_pie_ambos") if len(periodos) > 1 else ""))

# --- Métricas ---
seccion(t("est.metricas_t"))
for p in periodos:
    mp = metricas.get(p) or {}
    st.markdown(
        t(
            "est.metricas_periodo",
            p=nombre_periodo(p),
            a=fecha_texto(mp.get("inicio")),
            b=fecha_texto(mp.get("fin")),
            n=mp.get("n_meses") or "—",
        )
    )
    st.dataframe(tabla_metricas(mp), hide_index=True, width="stretch")
st.caption(t("est.metricas_pie"))

# --- Rejilla de validación ---
rejilla = rejilla_df(datos.get("rejilla_validacion"))
if not rejilla.empty:
    seccion(t("est.rejilla_t"))
    referencia = ((metricas.get("validacion") or {}).get("comprar_mantener") or {}).get("sharpe")
    grafica(
        rejilla_figura(rejilla, umbral, eleccion.get("horizonte"), referencia),
        key=f"rejilla_{ticker}_{moneda}",
    )
    st.caption(t("est.rejilla_pie"))

# --- Supuestos ---
with st.expander(t("est.supuestos_t"), expanded=False, icon=":material/info:"):
    supuestos = datos.get("supuestos") or {}
    lineas = [
        f"- **{clave.replace('_', ' ').capitalize()}:** "
        f"{markdown_seguro(nota_servicio_es(str(texto)).replace(chr(10), ' '))}"
        for clave, texto in (supuestos.items() if isinstance(supuestos, dict) else [])
    ]
    lineas += [t("est.sup.moneda"), t("est.sup.indice"), t("est.sup.costos")]
    if datos.get("nota_adr008"):
        lineas.append(
            f"- **ADR-008:** "
            f"{markdown_seguro(nota_servicio_es(str(datos['nota_adr008'])).replace(chr(10), ' '))}"
        )
    st.markdown("\n".join(lineas))

aviso()
