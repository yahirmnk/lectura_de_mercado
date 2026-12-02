"""Asistente IA: explicación en lenguaje natural de una simulación (POST /explicacion).

La explicación se pide en el idioma activo (`idioma` = "es" | "en"); la caché incluye el
idioma, así que cambiar de idioma pide (una vez) el texto en el otro idioma.
"""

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
from app.components.pagina import ayuda_basica, cargar, es_basico, filtros_laterales, iniciar
from app.components.theme import insignia, insignias, kpi, nota, seccion
from app.i18n import idioma, t

iniciar(t("asis.subtitulo"))
BASICO = es_basico()
ayuda_basica(t("basico.asis.pasos"))
historial: list[dict] = st.session_state.setdefault("historial_simulaciones", [])

# --- Filtros (el Modo básico los oculta) ---
if BASICO:
    filtro_inst: list[str] = []
    id_manual = str(st.query_params.get("sim", "")).strip()
else:
    with st.sidebar:
        filtros_laterales(t("asis.filtros"))
        instrumentos_hist = sorted({h["instrumento"] for h in historial})
        filtro_inst = st.multiselect(
            t("asis.filtro_inst"),
            instrumentos_hist,
            default=[],
            placeholder=t("asis.todos"),
            key="asis_filtro",
        )
        # ?sim=<id> abre una simulación guardada (enlace directo; lo usan las capturas).
        st.session_state.setdefault("asis_id", str(st.query_params.get("sim", "")))
        id_manual = st.text_input(
            t("asis.id"),
            placeholder=t("asis.id_ph"),
            help=t("asis.id_ayuda"),
            key="asis_id",
        ).strip()

if id_manual and id_manual != st.session_state.get("_id_manual_procesado"):
    try:
        uuid.UUID(id_manual)
    except ValueError:
        nota(t("asis.id_invalido"), "aviso")
    else:
        try:
            sim_manual = api.obtener_simulacion(id_manual)
        except api.ErrorAPI as exc:
            nota(exc.mensaje, "aviso", t("asis.no_encontrada"))
        else:
            api.registrar_simulacion(sim_manual)
            st.session_state["ultima_simulacion_id"] = sim_manual["id"]
            st.session_state["_id_manual_procesado"] = id_manual

if not historial:
    seccion(t("asis.sin_sim"))
    nota(t("asis.sin_sim_nota"), "info")
    catalogo = cargar(api.instrumentos)
    por_clave = {i["clave"]: i for i in catalogo}
    with st.form("form_rapido", border=False):
        a, b, c, d = st.columns([2.2, 1.2, 1.4, 1], vertical_alignment="bottom")
        with a:
            inst = st.selectbox(
                t("sim.instrumento"),
                list(por_clave),
                format_func=lambda k: etiqueta_instrumento(por_clave[k]),
            )
        with b:
            monto = st.number_input(
                t("comp.monto"), 100.0, 100_000_000.0, 10_000.0, 1_000.0, "%.0f"
            )
        with c:
            plazo = st.slider(t("sim.plazo"), 1.0, 30.0, 5.0, 0.5, format="%.1f")
        with d:
            if st.form_submit_button(
                t("sim.simular"), icon=":material/play_arrow:", type="primary", width="stretch"
            ):
                sim_nueva = cargar(api.simular_en_sesion, monto, plazo, inst)
                st.session_state["ultima_simulacion_id"] = sim_nueva["id"]
                st.rerun()
    st.stop()

visibles = [h for h in historial if not filtro_inst or h["instrumento"] in filtro_inst]
if not visibles:
    nota(t("asis.sin_coincidencias"), "aviso")
    st.stop()

ids = [h["id"] for h in visibles]
ultima = st.session_state.get("ultima_simulacion_id")
por_id = {h["id"]: h for h in visibles}
elegido = st.selectbox(
    t("asis.simulacion"),
    ids,
    index=ids.index(ultima) if ultima in ids else 0,
    format_func=lambda i: etiqueta_simulacion(por_id[i]),
)
sim = por_id[elegido]
moneda = moneda_simulacion(sim)
rt = sim.get("rendimiento_total") or {}

seccion(t("asis.resultado"))
insignias(
    insignia(
        t("sim.badge_corto", plazo=plazo_simulacion(sim))
        if es_corto(sim)
        else t("sim.badge_largo_plazo", plazo=plazo_simulacion(sim)),
        "aviso" if es_corto(sim) else "acento",
    )
)
if es_accion(sim):
    nota(texto_sesgo(sim), "aviso", t("asis.sesgo_t"), destacada=True)
k1, k2, k3, k4 = st.columns(4)
with k1:
    kpi(
        t("kpi.p10"),
        dinero(sim["p10"], moneda),
        pct_flecha(rt.get("p10")),
        sim["p10"] >= sim["monto"],
    )
with k2:
    kpi(
        t("kpi.p50"),
        dinero(sim["p50"], moneda),
        pct_flecha(rt.get("p50")),
        sim["p50"] >= sim["monto"],
    )
with k3:
    kpi(
        t("kpi.p90"),
        dinero(sim["p90"], moneda),
        pct_flecha(rt.get("p90")),
        sim["p90"] >= sim["monto"],
    )
with k4:
    kpi(
        t("asis.prob"),
        pct(sim["prob_perdida"], 0),
        t("asis.alta") if sim["prob_perdida"] >= 0.2 else t("asis.baja"),
        sim["prob_perdida"] < 0.2,
    )

seccion(t("asis.explicacion"))
with st.spinner(t("asis.redactando")):
    explicacion = cargar(api.explicar, str(sim["id"]), idioma())
if explicacion.get("fuente") == "llm":
    origen = insignia(t("asis.badge_llm"), "acento")
    pie = t("asis.pie_llm")
else:
    origen = insignia(t("asis.badge_plantilla"), "aviso")
    pie = t("asis.pie_plantilla")
insignias(origen)
with st.chat_message("assistant", avatar=":material/smart_toy:"):
    st.markdown(markdown_seguro(explicacion.get("texto", "")))
st.caption(pie)

if st.button(t("asis.regenerar"), icon=":material/autorenew:"):
    api.explicar.clear()
    st.rerun()
