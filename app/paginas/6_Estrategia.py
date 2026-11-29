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
    NOMBRES_PERIODO,
    PERIODOS,
    curva_capital,
    curva_df,
    episodios_fuera,
    es_filtro_estres,
    horizonte_texto,
    lectura_periodo,
    nombre_activo,
    periodos_seleccionados,
    rejilla_df,
    rejilla_figura,
    tabla_metricas,
    texto_episodio,
    veredicto,
)
from app.components.formato import markdown_seguro, numero, pct
from app.components.pagina import detener_con_error, iniciar
from app.components.theme import aviso, insignia, kpi, nota, seccion

VEREDICTO_KPI = {
    "empata": ("■ Empata", None),
    "gana": ("▲ Gana", True),
    "pierde": ("▼ Pierde", False),
    "sin datos": ("— Sin datos", None),
}


def no_disponible(mensaje: str, titulo: str = "Backtest · aún no disponible") -> None:
    """Nota amable cuando no hay backtest, el aviso legal y detiene la página."""
    nota(mensaje, "aviso", titulo)
    aviso()
    st.stop()


salud = iniciar("Estrategia con el escenario pesimista (P10) · backtest histórico educativo")

# --- Filtros ---
with st.sidebar:
    st.markdown('<div class="pa-section">// Filtros · Estrategia</div>', unsafe_allow_html=True)
    activos = st.session_state.get("_activos_estrategia") or list(ACTIVOS_PREDETERMINADOS)
    ticker = st.selectbox("Activo", activos, format_func=nombre_activo, key="estrategia_activo")
    moneda = st.radio(
        "Moneda",
        list(MONEDAS),
        horizontal=True,
        key="estrategia_moneda",
        help="MXN es el caso principal; USD es una aproximación porque CETES sigue en pesos.",
    )
    periodo = st.radio(
        "Periodo",
        list(PERIODOS),
        format_func=PERIODOS.get,
        key="estrategia_periodo",
    )

if salud is not None and salud.get("estrategia_disponible") is False:
    no_disponible(api.MENSAJE_BACKTEST_NO_DISPONIBLE)

try:
    datos = api.backtest_estrategia(ticker, moneda)
except api.ErrorAPI as exc:
    if exc.codigo in api.CODIGOS_BACKTEST_NO_DISPONIBLE:
        no_disponible(api.MENSAJE_BACKTEST_NO_DISPONIBLE)
    if exc.codigo == 422:
        no_disponible(
            f"La combinación elegida no está en el backtest ({exc.mensaje}). "
            "Prueba con otro activo o moneda.",
            "Combinación no disponible",
        )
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

st.markdown(
    " ".join(
        [
            insignia(f"{activo} · {datos.get('moneda') or moneda}", "acento"),
            insignia(f"Regla: P10 a {horizonte} > {umbral_txt}", "sube"),
            insignia("Predicciones fuera de muestra"),
            insignia("Umbral elegido solo con validación", "aviso"),
            insignia(f"Versión {datos.get('version') or '—'}"),
        ]
    ),
    unsafe_allow_html=True,
)

# --- La regla ---
seccion("La regla, en pocas palabras")
nota(
    f"Cada fin de mes se mira el escenario pesimista (P10) que el modelo predice para los "
    f"próximos {horizonte} del {activo}. Si ese P10 es mejor que {umbral_txt}, el dinero se "
    f"queda invertido en el índice; si es peor, se pasa a CETES 28 hasta el siguiente mes. "
    "Cada cambio entre índice y CETES cuesta 0.1 %.\n"
    "Las predicciones son fuera de muestra: el modelo se reentrena cada año solo con datos "
    "que ya existían en cada fecha. El horizonte y el umbral se eligieron únicamente con el "
    "periodo de validación; el test se evaluó una sola vez con esa regla congelada.",
    "info",
    "¿Cómo decide la estrategia?",
)
if (datos.get("moneda") or moneda) == "USD":
    nota(
        "Vista en dólares: es una aproximación de sensibilidad, porque CETES sigue siendo un "
        "instrumento en pesos. El caso principal es MXN.",
        "aviso",
        "USD es aproximado",
    )

# --- KPIs ---
seccion(f"Indicadores · {NOMBRES_PERIODO[principal]}")
e = m_principal.get("estrategia") or {}
b = m_principal.get("comprar_mantener") or {}
v = veredicto(m_principal)
episodios = episodios_fuera(curva_principal)
k1, k2, k3, k4 = st.columns(4)
with k1:
    texto_v, positivo_v = VEREDICTO_KPI[v]
    kpi(
        f"Estrategia vs comprar y mantener ({NOMBRES_PERIODO[principal].lower()})",
        texto_v,
        f"Rend. anual {pct(e.get('rendimiento_anualizado'), 2, signo=True)} vs "
        f"{pct(b.get('rendimiento_anualizado'), 2, signo=True)}",
        positivo_v,
    )
with k2:
    se, sb = e.get("sharpe"), b.get("sharpe")
    juicio = "■ igual" if v == "empata" else ("▲ mayor" if (se or 0) > (sb or 0) else "▼ menor")
    kpi(
        "Sharpe de la estrategia",
        numero(se),
        f"{juicio} · comprar y mantener {numero(sb)}",
        None if v == "empata" else (se or 0) > (sb or 0),
    )
with k3:
    ce, cb = e.get("caida_maxima"), b.get("caida_maxima")
    mejor_caida = None
    if isinstance(ce, int | float) and isinstance(cb, int | float) and abs(ce - cb) > 1e-6:
        mejor_caida = ce > cb
    kpi(
        "Caída máxima de la estrategia",
        pct(ce, 1),
        ("■ igual" if mejor_caida is None else ("▲ menor caída" if mejor_caida else "▼ mayor"))
        + f" · comprar y mantener {pct(cb, 1)}",
        mejor_caida,
    )
with k4:
    meses_fuera = sum(ep["meses"] for ep in episodios)
    kpi(
        "Salidas del mercado",
        f"{len(episodios)}",
        f"{meses_fuera} meses en CETES · {numero(e.get('operaciones'), 0)} operaciones",
        None,
        ayuda="; ".join(texto_episodio(ep) for ep in episodios) or "Nunca salió del índice.",
    )

# --- Lectura honesta ---
seccion("Lectura honesta (generada desde los números)")
for p in periodos:
    texto, tipo = lectura_periodo(
        NOMBRES_PERIODO[p], metricas.get(p), curva_df(curvas.get(p)), p == "validacion"
    )
    nota(texto, tipo, f"{NOMBRES_PERIODO[p]} · {activo} en {datos.get('moneda') or moneda}")
if es_filtro_estres(datos):
    nota(
        "El P10 funciona como filtro de estrés extremo, no como market timing: la regla casi "
        "nunca opera y solo saca el dinero del índice cuando el escenario pesimista es muy "
        "malo. Umbrales más exigentes (más cercanos a 0 %) generan muchas operaciones y, "
        "después de costos, empeoran el resultado en validación.",
        "sube",
        "La idea clave",
        destacada=True,
    )
else:
    nota(
        "Con este activo y moneda la regla opera con frecuencia: se parece más a market "
        "timing que a un filtro de estrés extremo. Revisa la tabla: cada cambio cuesta 0.1 %.",
        "aviso",
        "La idea clave",
        destacada=True,
    )
if datos.get("conclusion"):
    nota(datos["conclusion"], "info", "Conclusión del backtest (API)")

# --- Curva de capital ---
seccion(f"Curva de capital · base 100 · {PERIODOS[periodo]}")
st.plotly_chart(
    curva_capital(curvas, periodos, datos.get("moneda") or moneda),
    width="stretch",
    key=f"curva_{ticker}_{moneda}_{periodo}",
)
st.caption(
    "Franjas ámbar y marcas ■: meses en que la estrategia estuvo en CETES (fuera del índice). "
    + (
        "Con ambos periodos, el test continúa desde el último valor de validación (los meses "
        "entre ambos se omiten por la purga del horizonte) y el eje está en escala logarítmica."
        if len(periodos) > 1
        else ""
    )
)

# --- Métricas ---
seccion("Métricas · ▲▼ respecto a comprar y mantener")
for p in periodos:
    mp = metricas.get(p) or {}
    st.markdown(
        f"**{NOMBRES_PERIODO[p]}** · {mp.get('inicio') or '—'} → {mp.get('fin') or '—'} · "
        f"{mp.get('n_meses') or '—'} meses"
    )
    st.dataframe(tabla_metricas(mp), hide_index=True, width="stretch")
st.caption(
    "▲ mejor / ▼ peor / = igual frente a comprar y mantener. En volatilidad, menor es mejor; "
    "en caída máxima, más cercana a 0 % es mejor. El Sharpe de CETES no aplica (es la tasa "
    "libre de riesgo)."
)

# --- Rejilla de validación ---
rejilla = rejilla_df(datos.get("rejilla_validacion"))
if not rejilla.empty:
    seccion("Cómo se eligió el umbral · rejilla de validación")
    referencia = ((metricas.get("validacion") or {}).get("comprar_mantener") or {}).get("sharpe")
    st.plotly_chart(
        rejilla_figura(rejilla, umbral, eleccion.get("horizonte"), referencia),
        width="stretch",
        key=f"rejilla_{ticker}_{moneda}",
    )
    st.caption(
        "Cada punto es una regla candidata evaluada solo en validación (Sharpe en MXN). El "
        "criterio suaviza entre umbrales vecinos y penaliza operar más de 4 veces al año."
    )

# --- Supuestos ---
with st.expander("Supuestos del backtest", expanded=False):
    supuestos = datos.get("supuestos") or {}
    lineas = [
        f"- **{clave.replace('_', ' ').capitalize()}:** {markdown_seguro(str(texto))}"
        for clave, texto in (supuestos.items() if isinstance(supuestos, dict) else [])
    ]
    lineas += [
        "- **Moneda:** el caso principal es MXN (índice convertido con el tipo de cambio FIX y "
        "CETES en pesos); USD es una aproximación.",
        "- **Índice de precio:** S&P 500 y Nasdaq sin dividendos; la estrategia y comprar y "
        "mantener quedan por debajo de un fondo real, lo que favorece relativamente a CETES.",
        "- **Costos:** 0.1 % por cada cambio entre índice y CETES; sin impuestos ni comisiones "
        "de custodia.",
    ]
    if datos.get("nota_adr008"):
        lineas.append(f"- **ADR-008:** {markdown_seguro(str(datos['nota_adr008']))}")
    st.markdown("\n".join(lineas))
    if datos.get("aviso"):
        st.caption(datos["aviso"])

aviso()
