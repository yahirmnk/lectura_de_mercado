"""Simulador: monto, plazo, horizonte e instrumento → abanico P10/P50/P90, pérdida, CETES e
inflación.

Horizontes: largo plazo (modelo de 12 meses encadenado a varios años) o corto plazo (1 o 3
meses, modelo propio con variables técnicas). Los cortos no disponibles se muestran con una
nota amable, nunca con un error.

Acciones individuales (MSFT, NVDA, WALMEX.MX): solo largo plazo, en su moneda (WALMEX.MX en
MXN) y siempre con la nota de sesgo de supervivencia.
"""

import pandas as pd
import streamlit as st

from app.components import api
from app.components.formato import (
    TIPOS,
    dinero,
    es_accion,
    es_corto,
    es_numero,
    etiqueta_instrumento,
    filtrar_instrumentos,
    flecha,
    horizonte_permitido,
    instrumento_disponible,
    meses_texto,
    moneda_simulacion,
    nombre_perfil,
    pct,
    pct_flecha,
    perfiles_catalogo,
    plazo_simulacion,
    rendimiento_real,
    sugerencia_referencia,
    texto_sesgo,
    valor_inflacion,
)
from app.components.graficas import abanico
from app.components.pagina import cargar, detener_con_error, iniciar
from app.components.theme import aviso, insignia, kpi, nota, seccion

CETES = "CETES28"
NOTA_ACCION_SOLO_LARGO = (
    "Las acciones individuales solo tienen proyección de largo plazo (modelo de 12 meses): "
    "sus modelos de 1 y 3 meses no se entrenaron. Te mostramos el largo plazo; para el "
    "corto plazo elige un índice, un ETF o CETES."
)
TITULO_SESGO = "Acción individual · sesgo de supervivencia y riesgo concentrado"
EXPLICACION_HORIZONTE = {
    "largo": (
        "Proyección a varios años: el primer año usa el modelo de 12 meses con las condiciones "
        "actuales y los siguientes, cuantiles históricos. El rango P10–P90 se ensancha con el "
        "plazo, pero por año la incertidumbre relativa es menor: los años buenos y malos "
        "tienden a compensarse."
    ),
    "corto": (
        "El corto plazo usa un modelo distinto, entrenado para el rendimiento de 1 o 3 meses "
        "con variables técnicas (impulso de las últimas semanas, RSI, distancia a la media de "
        "20 días, volatilidad reciente, correlación y beta). El rango en dinero es más "
        "estrecho porque hay menos tiempo, pero la incertidumbre relativa es mayor: en pocas "
        "semanas domina el ruido del mercado y la mediana dice poco; fíjate en el rango "
        "P10–P90 y en la probabilidad de perder."
    ),
}

iniciar("Simulador de escenarios · ¿cuánto podría valer tu inversión?")
catalogo_completo = cargar(api.instrumentos)
catalogo = [i for i in catalogo_completo if instrumento_disponible(i)] or catalogo_completo
no_disponibles = [i["clave"] for i in catalogo_completo if i not in catalogo]
claves_validas = {i["clave"] for i in catalogo}

estado = st.session_state.setdefault(
    "simulador", {"monto": 10_000.0, "plazo": 5.0, "instrumento": "SPY"}
)
estado.setdefault("horizonte", api.HORIZONTE_LARGO)
horizontes = {h["clave"]: h for h in api.horizontes()}
if estado["horizonte"] not in horizontes:
    estado["horizonte"] = api.HORIZONTE_LARGO
if estado["instrumento"] not in claves_validas and catalogo:
    estado["instrumento"] = catalogo[0]["clave"]

# --- Filtros ---
with st.sidebar:
    st.markdown('<div class="pa-section">// Filtros · Simulador</div>', unsafe_allow_html=True)
    perfiles = st.multiselect(
        "Perfil de riesgo (K-Means)",
        perfiles_catalogo(catalogo),
        default=[],
        format_func=nombre_perfil,
        placeholder="Todos los perfiles",
    )
    tipos = st.multiselect(
        "Tipo de instrumento",
        [t for t in TIPOS if any(i.get("tipo") == t for i in catalogo)] or list(TIPOS),
        default=[],
        format_func=lambda t: TIPOS.get(t, t),
        placeholder="Todos los tipos",
    )
    if no_disponibles:
        st.caption(f"No disponibles por ahora: {', '.join(no_disponibles)}.")
    comparar_cetes = st.toggle("Comparar contra CETES 28", value=True)
    ver_muestras = st.toggle("Mostrar trayectorias simuladas", value=False)

opciones = filtrar_instrumentos(catalogo, perfiles, tipos) or catalogo
if perfiles or tipos:
    if opciones is catalogo:
        st.sidebar.caption("Ningún instrumento cumple los filtros; se muestran todos.")
por_clave = {i["clave"]: i for i in catalogo}
claves = [i["clave"] for i in opciones]

inst_actual = por_clave.get(estado["instrumento"])


def _etiqueta_horizonte(c: str) -> str:
    """Etiqueta del horizonte; marca los que no aplican a la acción elegida."""
    if not horizonte_permitido(inst_actual, c):
        return f"{horizontes[c]['etiqueta']} · no disponible para acciones"
    return horizontes[c]["etiqueta"] + ("" if horizontes[c]["disponible"] else " · próximamente")


if "horizonte_simulador" not in st.session_state:  # restaura la elección al volver
    st.session_state["horizonte_simulador"] = estado["horizonte"]
horizonte = st.radio(
    "Horizonte de la proyección",
    list(horizontes),
    key="horizonte_simulador",
    horizontal=True,
    format_func=_etiqueta_horizonte,
    help="El largo plazo proyecta a varios años; el corto plazo, a 1 o 3 meses. Las acciones "
    "individuales solo admiten el largo plazo.",
)
estado["horizonte"] = horizonte
info_h = horizontes[horizonte]
corto = horizonte != api.HORIZONTE_LARGO
if corto and not horizonte_permitido(inst_actual, horizonte):
    # Acción individual con horizonte corto: se usa el largo plazo con una nota amable.
    nota(NOTA_ACCION_SOLO_LARGO, "info", f"{info_h['etiqueta']} · solo índices, ETFs y CETES")
    horizonte, corto = api.HORIZONTE_LARGO, False
    info_h = horizontes[horizonte]
elif not info_h["disponible"]:
    nota(
        f"{api.MOTIVO_CORTO_NO_DISPONIBLE} Mientras tanto, elige «"
        f"{horizontes[api.HORIZONTE_LARGO]['etiqueta']}» para proyectar tu inversión.",
        "info",
        f"{info_h['etiqueta']} · aún no disponible",
    )
    aviso()
    st.stop()

with st.form("form_simulador", border=False):
    f1, f2, f3, f4 = st.columns([2.2, 1.3, 1.6, 0.9], vertical_alignment="bottom")
    with f1:
        indice_actual = (
            claves.index(estado["instrumento"]) if estado["instrumento"] in claves else 0
        )
        instrumento = st.selectbox(
            "Instrumento",
            claves,
            index=indice_actual,
            format_func=lambda c: etiqueta_instrumento(por_clave[c]),
        )
    with f2:
        monto = st.number_input(
            f"Monto a invertir ({(inst_actual or {}).get('moneda') or 'USD'})",
            min_value=100.0,
            max_value=100_000_000.0,
            value=float(estado["monto"]),
            step=1_000.0,
            format="%.0f",
            help="Se interpreta en la moneda del instrumento (USD o MXN).",
        )
    with f3:
        if corto:
            st.text_input(
                "Plazo (fijo en corto plazo)",
                value=meses_texto(info_h["meses"]),
                disabled=True,
                key=f"plazo_fijo_{horizonte}",
                help="En corto plazo el plazo es el propio horizonte del modelo.",
            )
            plazo = float(estado["plazo"])
        else:
            plazo = st.slider(
                "Plazo (años)",
                min_value=1.0,
                max_value=30.0,
                value=float(estado["plazo"]),
                step=0.5,
                format="%.1f",
            )
    with f4:
        enviado = st.form_submit_button("▶ Simular", width="stretch")
if enviado:
    h_elegido = st.session_state["horizonte_simulador"]
    nuevo = por_clave[instrumento]
    cambia_horizonte = horizonte_permitido(inst_actual, h_elegido) != horizonte_permitido(
        nuevo, h_elegido
    )
    cambia_moneda = (inst_actual or {}).get("moneda") != nuevo.get("moneda")
    estado.update(monto=monto, plazo=plazo, instrumento=instrumento)
    if cambia_horizonte or cambia_moneda:  # el horizonte o la moneda del formulario cambian
        st.rerun()

inst = por_clave[estado["instrumento"]]
with st.spinner("Simulando 10,000 escenarios…"):
    if corto:
        try:
            sim = api.simular_en_sesion(
                estado["monto"], estado["plazo"], estado["instrumento"], horizonte
            )
        except api.ErrorAPI as exc:
            if exc.codigo is None:  # la API no responde: mismo trato que en largo plazo
                detener_con_error(exc.mensaje)
            nota(
                f"{api.MOTIVO_CORTO_NO_DISPONIBLE} Por ahora el servicio no pudo calcular "
                f"«{info_h['etiqueta']}»; prueba con el largo plazo.",
                "info",
                "Corto plazo · aún no disponible",
            )
            aviso()
            st.stop()
    else:
        sim = cargar(api.simular_en_sesion, estado["monto"], estado["plazo"], estado["instrumento"])
st.session_state["ultima_simulacion_id"] = sim["id"]
moneda = moneda_simulacion(sim, inst)
accion = es_accion(inst) or es_accion(sim)

es_cetes = sim["instrumento"] == CETES
comparacion = None
if comparar_cetes and not es_cetes and CETES in claves_validas:
    try:
        comparacion = api.simular_en_sesion(estado["monto"], estado["plazo"], CETES, horizonte)
    except api.ErrorAPI:
        comparacion = None
try:
    inflacion = (api.mercado(2000).get("indicadores") or {}).get("inflacion_anual")
except api.ErrorAPI:
    inflacion = None
if not es_numero(inflacion):
    inflacion = sim.get("inflacion_anual_supuesta") or (comparacion or {}).get(
        "inflacion_anual_supuesta"
    )

monto_v, plazo_v = float(sim["monto"]), float(sim["plazo_anios"])
plazo_txt = plazo_simulacion(sim)
sim_corto = es_corto(sim)
rt = sim.get("rendimiento_total") or {}

# --- Resultado ---
seccion(f"Resultado · {sim['instrumento']} · {dinero(monto_v, moneda)} · {plazo_txt}")
st.markdown(
    " ".join(
        [
            insignia(
                f"Horizonte corto · {plazo_txt}" if sim_corto else "Horizonte largo · 12 meses",
                "aviso" if sim_corto else "acento",
            ),
            *([insignia("⚠ Acción individual", "aviso")] if accion else []),
            insignia(f"Perfil {inst.get('perfil_riesgo') or '—'}", "acento"),
            *(
                [
                    insignia(
                        "Año 1: modelo ML"
                        if sim["alternativa_anio1"] == "modelo"
                        else "Año 1: baseline histórico"
                    )
                ]
                if sim.get("alternativa_anio1")
                else []
            ),
            insignia(f"Modelo {sim.get('version_modelo') or '—'}"),
            insignia(f"Condiciones al {sim.get('fecha_condiciones') or 'hoy'}"),
            insignia(f"{sim.get('n_sims') or 0:,} escenarios"),
        ]
    ),
    unsafe_allow_html=True,
)
st.write("")
if accion:
    nota(
        f"{texto_sesgo(sim, inst)}\n{sugerencia_referencia([sim['instrumento']], [moneda])}",
        "aviso",
        TITULO_SESGO,
        destacada=True,
    )
k1, k2, k3, k4 = st.columns(4)
with k1:
    kpi(
        "Pesimista (P10)",
        dinero(sim["p10"], moneda),
        f"{pct_flecha(rt.get('p10'))} total",
        sim["p10"] >= monto_v,
        ayuda="Solo 1 de cada 10 escenarios termina por debajo de este valor.",
    )
with k2:
    kpi(
        "Central (P50)",
        dinero(sim["p50"], moneda),
        (
            f"{pct_flecha(rt.get('p50'))} en {plazo_txt}"
            if sim_corto
            else f"{pct_flecha(rt.get('p50'))} total · "
            f"{pct(sim.get('rendimiento_anualizado_p50'))} anual"
        ),
        sim["p50"] >= monto_v,
        ayuda="La mitad de los escenarios termina arriba y la mitad abajo.",
    )
with k3:
    kpi(
        "Optimista (P90)",
        dinero(sim["p90"], moneda),
        f"{pct_flecha(rt.get('p90'))} total",
        sim["p90"] >= monto_v,
        ayuda="Solo 1 de cada 10 escenarios termina por encima de este valor.",
    )
with k4:
    prob = float(sim["prob_perdida"])
    kpi(
        "Probabilidad de perder",
        pct(prob, 0),
        f"{'▼' if prob >= 0.2 else '▲'} {round(prob * 10)} de cada 10 escenarios terminan "
        f"con menos de lo invertido",
        prob < 0.2,
    )

nota(sim.get("nota_moneda", ""), "aviso", f"Moneda · {moneda}")
nota(
    EXPLICACION_HORIZONTE["corto" if sim_corto else "largo"],
    "info",
    f"Horizonte · {plazo_txt if sim_corto else 'largo plazo'}",
)

st.plotly_chart(
    abanico(sim, inflacion, comparacion, ver_muestras, moneda),
    width="stretch",
)

# --- Comparación ---
seccion("¿Le gana a la inflación y a CETES?")
necesario = valor_inflacion(monto_v, inflacion, plazo_v)
real_p50 = rendimiento_real(rt.get("p50", 0.0), inflacion, plazo_v)
c1, c2, c3 = st.columns(3)
with c1:
    kpi(
        "Necesitas para no perder poder de compra",
        dinero(necesario, moneda),
        f"inflación México {pct(inflacion, 2)} anual × {plazo_txt}",
        ayuda="Monto que compra lo mismo que hoy al final del plazo.",
    )
with c2:
    gana = es_numero(real_p50) and real_p50 > 0
    kpi(
        "Escenario central vs inflación",
        "▲ Le gana" if gana else "▼ No le gana",
        f"{pct(real_p50, 1, signo=True)} real en el plazo",
        gana,
    )
with c3:
    if es_cetes:
        kpi(
            "Valor real final (CETES)",
            dinero(sim.get("valor_real_final"), moneda),
            f"tasa {sim.get('tasa_anual_pct') or 0:.2f}% descontando inflación",
            (sim.get("valor_real_final") or 0) >= monto_v,
        )
    elif comparacion is not None:
        rt_c = (comparacion.get("rendimiento_total") or {}).get("p50", 0.0)
        dif = rt.get("p50", 0.0) - rt_c
        kpi(
            "Central vs CETES 28",
            f"{flecha(dif)} {dif * 100:+.1f} pts",
            f"{sim['instrumento']} {pct(rt.get('p50'), 1, True)} vs CETES {pct(rt_c, 1, True)}",
            dif > 0,
        )
    else:
        kpi("Central vs CETES 28", "—", "activa la comparación en los filtros")

filas = []
rt_cetes = (comparacion.get("rendimiento_total") or {}).get("p50") if comparacion else None
for clave, nombre in (("p10", "Pesimista P10"), ("p50", "Central P50"), ("p90", "Optimista P90")):
    r = rt.get(clave)
    rr = rendimiento_real(r, inflacion, plazo_v) if r is not None else None
    filas.append(
        {
            "Escenario": nombre,
            f"Valor final ({moneda})": dinero(sim[clave], moneda),
            "Rend. total": pct(r, 1, True),
            "Rend. real": pct(rr, 1, True),
            "vs inflación": ("▲ gana" if (rr or 0) > 0 else "▼ pierde") if rr is not None else "—",
            "vs CETES 28": (
                ("▲ gana" if r > rt_cetes else "▼ pierde")
                if (rt_cetes is not None and r is not None)
                else "—"
            ),
        }
    )
st.dataframe(pd.DataFrame(filas), hide_index=True, width="stretch")
if comparacion is not None and moneda != "MXN":
    nota(
        "La comparación contra CETES y contra la inflación de México se hace en porcentaje "
        "con el mismo monto: CETES está en pesos y este instrumento en dólares, sin efecto del "
        "tipo de cambio.",
        "info",
    )

with st.expander("Supuestos del cálculo"):
    st.write(sim.get("supuestos", ""))
    st.caption(f"Id de la simulación: {sim['id']}")

st.page_link("paginas/4_Asistente_IA.py", label="Pide al asistente que te lo explique →", icon="💬")
aviso()
