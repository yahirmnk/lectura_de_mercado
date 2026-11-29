"""Asistente IA: explicación en lenguaje natural de una simulación (POST /explicacion)."""

import uuid

import streamlit as st

from app.components import api
from app.components.formato import (
    dinero,
    es_accion,
    es_corto,
    etiqueta_instrumento,
    etiqueta_simulacion,
    markdown_seguro,
    moneda_simulacion,
    pct,
    pct_flecha,
    plazo_simulacion,
    texto_sesgo,
)
from app.components.pagina import cargar, iniciar
from app.components.theme import aviso, insignia, kpi, nota, seccion

iniciar("Asistente IA · tu resultado explicado en lenguaje sencillo")
historial: list[dict] = st.session_state.setdefault("historial_simulaciones", [])

# --- Filtros ---
with st.sidebar:
    st.markdown('<div class="pa-section">// Filtros · Asistente</div>', unsafe_allow_html=True)
    instrumentos_hist = sorted({h["instrumento"] for h in historial})
    filtro_inst = st.multiselect("Instrumento", instrumentos_hist, default=[], placeholder="Todos")
    id_manual = st.text_input(
        "Abrir simulación por id",
        placeholder="p. ej. 3f2b8c1e-6a4d-…",
        help="El id aparece en «Supuestos del cálculo» del simulador.",
    ).strip()

if id_manual and id_manual != st.session_state.get("_id_manual_procesado"):
    try:
        uuid.UUID(id_manual)
    except ValueError:
        nota("El id no tiene un formato válido (debe ser un UUID).", "aviso")
    else:
        try:
            sim_manual = api.obtener_simulacion(id_manual)
        except api.ErrorAPI as exc:
            nota(exc.mensaje, "aviso", "No se encontró la simulación")
        else:
            api.registrar_simulacion(sim_manual)
            st.session_state["ultima_simulacion_id"] = sim_manual["id"]
            st.session_state["_id_manual_procesado"] = id_manual

if not historial:
    seccion("Aún no hay simulaciones en esta sesión")
    nota(
        "Haz una simulación rápida aquí o en el Simulador y el asistente te la explicará.",
        "info",
    )
    catalogo = cargar(api.instrumentos)
    por_clave = {i["clave"]: i for i in catalogo}
    with st.form("form_rapido", border=False):
        a, b, c, d = st.columns([2.2, 1.2, 1.4, 0.9], vertical_alignment="bottom")
        with a:
            inst = st.selectbox(
                "Instrumento",
                list(por_clave),
                format_func=lambda k: etiqueta_instrumento(por_clave[k]),
            )
        with b:
            monto = st.number_input("Monto", 100.0, 100_000_000.0, 10_000.0, 1_000.0, "%.0f")
        with c:
            plazo = st.slider("Plazo (años)", 1.0, 30.0, 5.0, 0.5, format="%.1f")
        with d:
            if st.form_submit_button("▶ Simular", width="stretch"):
                sim_nueva = cargar(api.simular_en_sesion, monto, plazo, inst)
                st.session_state["ultima_simulacion_id"] = sim_nueva["id"]
                st.rerun()
    aviso()
    st.stop()

visibles = [h for h in historial if not filtro_inst or h["instrumento"] in filtro_inst]
if not visibles:
    nota("Ninguna simulación de la sesión coincide con el filtro de instrumento.", "aviso")
    aviso()
    st.stop()

ids = [h["id"] for h in visibles]
ultima = st.session_state.get("ultima_simulacion_id")
por_id = {h["id"]: h for h in visibles}
elegido = st.selectbox(
    "Simulación a explicar",
    ids,
    index=ids.index(ultima) if ultima in ids else 0,
    format_func=lambda i: etiqueta_simulacion(por_id[i]),
)
sim = por_id[elegido]
moneda = moneda_simulacion(sim)
rt = sim.get("rendimiento_total") or {}

seccion("Resultado que se explica")
st.markdown(
    insignia(
        f"Horizonte corto · {plazo_simulacion(sim)}"
        if es_corto(sim)
        else f"Horizonte largo · {plazo_simulacion(sim)}",
        "aviso" if es_corto(sim) else "acento",
    ),
    unsafe_allow_html=True,
)
if es_accion(sim):
    nota(texto_sesgo(sim), "aviso", "Acción individual · sesgo de supervivencia", destacada=True)
k1, k2, k3, k4 = st.columns(4)
with k1:
    kpi(
        "Pesimista (P10)",
        dinero(sim["p10"], moneda),
        pct_flecha(rt.get("p10")),
        sim["p10"] >= sim["monto"],
    )
with k2:
    kpi(
        "Central (P50)",
        dinero(sim["p50"], moneda),
        pct_flecha(rt.get("p50")),
        sim["p50"] >= sim["monto"],
    )
with k3:
    kpi(
        "Optimista (P90)",
        dinero(sim["p90"], moneda),
        pct_flecha(rt.get("p90")),
        sim["p90"] >= sim["monto"],
    )
with k4:
    kpi(
        "Prob. de perder",
        pct(sim["prob_perdida"], 0),
        "▼ alta" if sim["prob_perdida"] >= 0.2 else "▲ baja",
        sim["prob_perdida"] < 0.2,
    )

seccion("Explicación")
with st.spinner("Redactando la explicación…"):
    explicacion = cargar(api.explicar, str(sim["id"]))
if explicacion.get("fuente") == "llm":
    origen = insignia("✦ Generado con IA (Gemini)", "acento")
    pie = "Texto redactado por un modelo de lenguaje a partir de los números de la simulación."
else:
    origen = insignia("Explicación automática (plantilla)", "aviso")
    pie = (
        "Explicación automática generada con una plantilla a partir de los números de la "
        "simulación (el modelo de lenguaje no está disponible en este momento)."
    )
st.markdown(origen, unsafe_allow_html=True)
with st.chat_message("assistant", avatar="🤖"):
    st.markdown(markdown_seguro(explicacion.get("texto", "")))
st.caption(pie)

if st.button("↻ Volver a generar"):
    api.explicar.clear()
    st.rerun()
aviso()
