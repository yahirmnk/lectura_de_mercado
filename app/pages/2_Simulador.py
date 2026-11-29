"""Simulador: monto, plazo e instrumento → abanico P10/P50/P90, pérdida, CETES e inflación."""

import pandas as pd
import streamlit as st

from app.components import api
from app.components.formato import (
    PERFILES,
    dinero,
    es_numero,
    etiqueta_instrumento,
    filtrar_instrumentos,
    flecha,
    pct,
    pct_flecha,
    plazo_texto,
    rendimiento_real,
    valor_inflacion,
)
from app.components.graficas import abanico
from app.components.pagina import cargar, iniciar
from app.components.theme import aviso, insignia, kpi, nota, seccion

CETES = "CETES28"
TIPOS = {"indice": "Índice", "etf": "ETF", "bancario": "Bancario"}

iniciar("Simulador de escenarios · ¿cuánto podría valer tu inversión?")
catalogo = cargar(api.instrumentos)
claves_validas = {i["clave"] for i in catalogo}

estado = st.session_state.setdefault(
    "simulador", {"monto": 10_000.0, "plazo": 5.0, "instrumento": "SPY"}
)
if estado["instrumento"] not in claves_validas and catalogo:
    estado["instrumento"] = catalogo[0]["clave"]

# --- Filtros ---
with st.sidebar:
    st.markdown('<div class="pa-section">// Filtros · Simulador</div>', unsafe_allow_html=True)
    perfiles = st.multiselect(
        "Perfil de riesgo (K-Means)",
        PERFILES,
        default=[],
        format_func=str.capitalize,
        placeholder="Todos los perfiles",
    )
    tipos = st.multiselect(
        "Tipo de instrumento",
        list(TIPOS),
        default=[],
        format_func=TIPOS.get,
        placeholder="Todos los tipos",
    )
    comparar_cetes = st.toggle("Comparar contra CETES 28", value=True)
    ver_muestras = st.toggle("Mostrar trayectorias simuladas", value=False)

opciones = filtrar_instrumentos(catalogo, perfiles, tipos) or catalogo
if perfiles or tipos:
    if opciones is catalogo:
        st.sidebar.caption("Ningún instrumento cumple los filtros; se muestran todos.")
por_clave = {i["clave"]: i for i in catalogo}
claves = [i["clave"] for i in opciones]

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
            "Monto a invertir",
            min_value=100.0,
            max_value=100_000_000.0,
            value=float(estado["monto"]),
            step=1_000.0,
            format="%.0f",
            help="Se interpreta en la moneda del instrumento (USD o MXN).",
        )
    with f3:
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
    estado.update(monto=monto, plazo=plazo, instrumento=instrumento)

inst = por_clave[estado["instrumento"]]
moneda = inst.get("moneda", "USD")
with st.spinner("Simulando 10,000 escenarios…"):
    sim = cargar(api.simular_en_sesion, estado["monto"], estado["plazo"], estado["instrumento"])
st.session_state["ultima_simulacion_id"] = sim["id"]

es_cetes = sim["instrumento"] == CETES
comparacion = None
if comparar_cetes and not es_cetes and CETES in claves_validas:
    try:
        comparacion = api.simular_en_sesion(estado["monto"], estado["plazo"], CETES)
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
rt = sim.get("rendimiento_total") or {}

# --- Resultado ---
seccion(f"Resultado · {sim['instrumento']} · {dinero(monto_v, moneda)} · {plazo_texto(plazo_v)}")
st.markdown(
    " ".join(
        [
            insignia(f"Perfil {inst.get('perfil_riesgo') or '—'}", "acento"),
            insignia(f"Modelo {sim.get('version_modelo') or '—'}"),
            insignia(f"Condiciones al {sim.get('fecha_condiciones') or 'hoy'}"),
            insignia(f"{sim.get('n_sims') or 0:,} escenarios"),
        ]
    ),
    unsafe_allow_html=True,
)
st.write("")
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
        f"{pct_flecha(rt.get('p50'))} total · {pct(sim.get('rendimiento_anualizado_p50'))} anual",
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
        f"inflación México {pct(inflacion, 2)} anual × {plazo_texto(plazo_v)}",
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

st.page_link("pages/4_Asistente_IA.py", label="Pide al asistente que te lo explique →", icon="💬")
aviso()
