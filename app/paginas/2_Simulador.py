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
    fecha_texto,
    filtrar_instrumentos,
    flecha,
    horizonte_permitido,
    instrumento_disponible,
    meses_texto,
    moneda_simulacion,
    nombre_perfil,
    nombre_tipo,
    pct,
    pct_flecha,
    perfil_texto,
    perfiles_catalogo,
    plazo_simulacion,
    rendimiento_real,
    sugerencia_referencia,
    texto_sesgo,
    valor_inflacion,
)
from app.components.graficas import abanico
from app.components.pagina import (
    ayuda_basica,
    cargar,
    detener_con_error,
    es_basico,
    filtros_laterales,
    iniciar,
)
from app.components.theme import (
    grafica,
    insignia,
    insignias,
    kpi,
    nota,
    nota_servicio_es,
    seccion,
)
from app.i18n import t, traducir_api

CETES = "CETES28"
BASICO = es_basico()

iniciar(t("sim.subtitulo"))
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

# --- Filtros (el Modo básico los oculta y usa valores sencillos) ---
if BASICO:
    perfiles, tipos, comparar_cetes, ver_muestras = [], [], True, False
else:
    with st.sidebar:
        filtros_laterales(t("sim.filtros"))
        perfiles = st.multiselect(
            t("filtro.perfil"),
            perfiles_catalogo(catalogo),
            default=[],
            format_func=nombre_perfil,
            placeholder=t("filtro.perfil_todos"),
            key="sim_perfiles",
        )
        tipos = st.multiselect(
            t("filtro.tipo"),
            [t_ for t_ in TIPOS if any(i.get("tipo") == t_ for i in catalogo)] or list(TIPOS),
            default=[],
            format_func=nombre_tipo,
            placeholder=t("filtro.tipo_todos"),
            key="sim_tipos",
        )
        if no_disponibles:
            st.caption(t("filtro.no_disponibles", claves=", ".join(no_disponibles)))
        comparar_cetes = st.toggle(t("sim.comparar_cetes"), value=True, key="sim_comparar_cetes")
        ver_muestras = st.toggle(t("sim.trayectorias"), value=False, key="sim_trayectorias")

opciones = filtrar_instrumentos(catalogo, perfiles, tipos) or catalogo
if perfiles or tipos:
    if opciones is catalogo:
        st.sidebar.caption(t("filtro.ninguno"))
por_clave = {i["clave"]: i for i in catalogo}
claves = [i["clave"] for i in opciones]

inst_actual = por_clave.get(estado["instrumento"])


def _etiqueta_horizonte(c: str) -> str:
    """Etiqueta del horizonte; marca los que no aplican a la acción elegida."""
    if not horizonte_permitido(inst_actual, c):
        return horizontes[c]["etiqueta"] + t("sim.no_acciones")
    return horizontes[c]["etiqueta"] + (
        "" if horizontes[c]["disponible"] else t("sim.proximamente")
    )


if BASICO:  # en Modo básico solo largo plazo (años), sin elegir horizonte
    horizonte = api.HORIZONTE_LARGO
    ayuda_basica(t("basico.sim.pasos"))
else:
    if "horizonte_simulador" not in st.session_state:  # restaura la elección al volver
        st.session_state["horizonte_simulador"] = estado["horizonte"]
    horizonte = st.radio(
        t("sim.horizonte"),
        list(horizontes),
        key="horizonte_simulador",
        horizontal=True,
        format_func=_etiqueta_horizonte,
        help=t("sim.horizonte_ayuda"),
    )
estado["horizonte"] = horizonte
info_h = horizontes[horizonte]
corto = horizonte != api.HORIZONTE_LARGO
if corto and not horizonte_permitido(inst_actual, horizonte):
    # Acción individual con horizonte corto: se usa el largo plazo con una nota amable.
    nota(t("sim.nota_solo_largo"), "info", t("sim.nota_solo_largo_t", h=info_h["etiqueta"]))
    horizonte, corto = api.HORIZONTE_LARGO, False
    info_h = horizontes[horizonte]
elif not info_h["disponible"]:
    nota(
        t(
            "sim.corto_no_disp",
            motivo=api.motivo_corto(),
            largo=horizontes[api.HORIZONTE_LARGO]["etiqueta"],
        ),
        "info",
        t("sim.aun_no_disp", h=info_h["etiqueta"]),
    )
    st.stop()

with st.form("form_simulador", border=False):
    f1, f2, f3, f4 = st.columns([2.2, 1.3, 1.6, 1], vertical_alignment="bottom")
    with f1:
        indice_actual = (
            claves.index(estado["instrumento"]) if estado["instrumento"] in claves else 0
        )
        instrumento = st.selectbox(
            t("basico.sim.instrumento") if BASICO else t("sim.instrumento"),
            claves,
            index=indice_actual,
            format_func=lambda c: etiqueta_instrumento(por_clave[c]),
            help=t("basico.sim.instrumento_ayuda") if BASICO else None,
        )
    with f2:
        moneda_form = (inst_actual or {}).get("moneda") or "USD"
        monto = st.number_input(
            t("basico.sim.monto" if BASICO else "sim.monto", moneda=moneda_form),
            min_value=100.0,
            max_value=100_000_000.0,
            value=float(estado["monto"]),
            step=1_000.0,
            format="%.0f",
            help=t("basico.sim.monto_ayuda") if BASICO else t("sim.monto_ayuda"),
        )
    with f3:
        if corto:
            st.text_input(
                t("sim.plazo_fijo"),
                value=meses_texto(info_h["meses"]),
                disabled=True,
                key=f"plazo_fijo_{horizonte}",
                help=t("sim.plazo_fijo_ayuda"),
            )
            plazo = float(estado["plazo"])
        else:
            plazo = st.slider(
                t("basico.sim.plazo") if BASICO else t("sim.plazo"),
                min_value=1.0,
                max_value=30.0,
                value=float(estado["plazo"]),
                step=1.0 if BASICO else 0.5,
                format="%.0f" if BASICO else "%.1f",
                help=t("basico.sim.plazo_ayuda") if BASICO else None,
            )
    with f4:
        enviado = st.form_submit_button(
            t("basico.sim.calcular") if BASICO else t("sim.simular"),
            icon=":material/play_arrow:",
            type="primary",
            width="stretch",
        )
if enviado:
    h_elegido = st.session_state.get("horizonte_simulador", horizonte)
    nuevo = por_clave[instrumento]
    cambia_horizonte = horizonte_permitido(inst_actual, h_elegido) != horizonte_permitido(
        nuevo, h_elegido
    )
    cambia_moneda = (inst_actual or {}).get("moneda") != nuevo.get("moneda")
    estado.update(monto=monto, plazo=plazo, instrumento=instrumento)
    if cambia_horizonte or cambia_moneda:  # el horizonte o la moneda del formulario cambian
        st.rerun()

inst = por_clave[estado["instrumento"]]
with st.spinner(t("sim.simulando")):
    if corto:
        try:
            sim = api.simular_en_sesion(
                estado["monto"], estado["plazo"], estado["instrumento"], horizonte
            )
        except api.ErrorAPI as exc:
            if exc.codigo is None:  # la API no responde: mismo trato que en largo plazo
                detener_con_error(exc.mensaje)
            nota(
                t("sim.corto_fallo", motivo=api.motivo_corto(), h=info_h["etiqueta"]),
                "info",
                t("sim.corto_no_disp_t"),
            )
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
if BASICO:
    seccion(
        t(
            "basico.sim.resultado",
            monto=dinero(monto_v, moneda),
            inst=sim["instrumento"],
            plazo=plazo_txt,
        )
    )
else:
    seccion(
        t("sim.resultado", inst=sim["instrumento"], monto=dinero(monto_v, moneda), plazo=plazo_txt)
    )
if not BASICO:  # detalles técnicos (modelo, condiciones, escenarios)
    insignias(
        insignia(
            t("sim.badge_corto", plazo=plazo_txt) if sim_corto else t("sim.badge_largo"),
            "aviso" if sim_corto else "acento",
        ),
        insignia(t("sim.badge_accion"), "aviso") if accion else "",
        insignia(t("sim.badge_perfil", perfil=perfil_texto(inst.get("perfil_riesgo"))), "acento"),
        insignia(
            t("sim.badge_anio1_modelo")
            if sim["alternativa_anio1"] == "modelo"
            else t("sim.badge_anio1_baseline")
        )
        if sim.get("alternativa_anio1")
        else "",
        insignia(t("sim.badge_modelo", v=sim.get("version_modelo") or "—")),
        insignia(
            t(
                "sim.badge_condiciones",
                fecha=fecha_texto(sim.get("fecha_condiciones"))
                if sim.get("fecha_condiciones")
                else t("comun.hoy"),
            )
        ),
        insignia(t("sim.badge_escenarios", n=f"{sim.get('n_sims') or 0:,}")),
    )
if accion:
    nota(
        f"{texto_sesgo(sim, inst)}\n{sugerencia_referencia([sim['instrumento']], [moneda])}",
        "aviso",
        t("sim.titulo_sesgo"),
        destacada=True,
    )
k1, k2, k3, k4 = st.columns(4)
with k1:
    kpi(
        t("basico.kpi.mal") if BASICO else t("kpi.p10"),
        dinero(sim["p10"], moneda),
        t("kpi.total", v=pct_flecha(rt.get("p10"))),
        sim["p10"] >= monto_v,
        ayuda=t("basico.kpi.mal_ayuda") if BASICO else t("kpi.p10_ayuda"),
    )
with k2:
    kpi(
        t("basico.kpi.normal") if BASICO else t("kpi.p50"),
        dinero(sim["p50"], moneda),
        (
            t("kpi.en_plazo", v=pct_flecha(rt.get("p50")), plazo=plazo_txt)
            if sim_corto
            else t(
                "kpi.total_anual",
                v=pct_flecha(rt.get("p50")),
                a=pct(sim.get("rendimiento_anualizado_p50")),
            )
        ),
        sim["p50"] >= monto_v,
        ayuda=t("basico.kpi.normal_ayuda") if BASICO else t("kpi.p50_ayuda"),
    )
with k3:
    kpi(
        t("basico.kpi.bien") if BASICO else t("kpi.p90"),
        dinero(sim["p90"], moneda),
        t("kpi.total", v=pct_flecha(rt.get("p90"))),
        sim["p90"] >= monto_v,
        ayuda=t("basico.kpi.bien_ayuda") if BASICO else t("kpi.p90_ayuda"),
    )
with k4:
    prob = float(sim["prob_perdida"])
    kpi(
        t("basico.kpi.perder") if BASICO else t("kpi.prob"),
        pct(prob, 0),
        (
            t("basico.kpi.perder_delta", n=round(prob * 10))
            if BASICO
            else t("kpi.prob_delta", f="▼" if prob >= 0.2 else "▲", n=round(prob * 10))
        ),
        prob < 0.2,
    )

n1, n2 = st.columns(2, gap="medium")
with n1:
    nota(
        traducir_api(sim.get("nota_moneda", "")),
        "aviso",
        t("sim.moneda_t", moneda=moneda),
        llenar=True,
    )
with n2:
    if BASICO:
        nota(
            t(
                "basico.sim.lectura",
                p50=dinero(sim["p50"], moneda),
                p10=dinero(sim["p10"], moneda),
                p90=dinero(sim["p90"], moneda),
                prob=pct(float(sim["prob_perdida"]), 0),
            ),
            "info",
            t("basico.sim.lectura_t"),
            llenar=True,
        )
    else:
        nota(
            t("sim.expl_corto" if sim_corto else "sim.expl_largo"),
            "info",
            t("sim.horizonte_t", h=plazo_txt if sim_corto else t("sim.largo_plazo")),
            llenar=True,
        )

grafica(abanico(sim, inflacion, comparacion, ver_muestras, moneda))

# --- Comparación ---
seccion(t("sim.vs"))
necesario = valor_inflacion(monto_v, inflacion, plazo_v)
real_p50 = rendimiento_real(rt.get("p50", 0.0), inflacion, plazo_v)
c1, c2, c3 = st.columns(3)
with c1:
    kpi(
        t("sim.kpi.necesitas"),
        dinero(necesario, moneda),
        t("sim.kpi.necesitas_delta", pi=pct(inflacion, 2), plazo=plazo_txt),
        ayuda=t("sim.kpi.necesitas_ayuda"),
    )
with c2:
    gana = es_numero(real_p50) and real_p50 > 0
    kpi(
        t("sim.kpi.vs_inflacion"),
        t("sim.kpi.le_gana") if gana else t("sim.kpi.no_le_gana"),
        t("sim.kpi.real_plazo", v=pct(real_p50, 1, signo=True)),
        gana,
    )
with c3:
    if es_cetes:
        kpi(
            t("sim.kpi.valor_real"),
            dinero(sim.get("valor_real_final"), moneda),
            t("sim.kpi.valor_real_delta", tasa=f"{sim.get('tasa_anual_pct') or 0:.2f}"),
            (sim.get("valor_real_final") or 0) >= monto_v,
        )
    elif comparacion is not None:
        rt_c = (comparacion.get("rendimiento_total") or {}).get("p50", 0.0)
        dif = rt.get("p50", 0.0) - rt_c
        kpi(
            t("sim.kpi.vs_cetes"),
            t("sim.kpi.pts", f=flecha(dif), v=f"{dif * 100:+.1f}"),
            t(
                "sim.kpi.vs_cetes_delta",
                inst=sim["instrumento"],
                a=pct(rt.get("p50"), 1, True),
                b=pct(rt_c, 1, True),
            ),
            dif > 0,
        )
    else:
        kpi(t("sim.kpi.vs_cetes"), "—", t("sim.kpi.activa"))

if not BASICO:  # tabla detallada y supuestos solo en Modo profesional
    filas = []
    rt_cetes = (comparacion.get("rendimiento_total") or {}).get("p50") if comparacion else None
    for clave in ("p10", "p50", "p90"):
        r = rt.get(clave)
        rr = rendimiento_real(r, inflacion, plazo_v) if r is not None else None
        filas.append(
            {
                t("tabla.escenario"): t(f"tabla.{clave}"),
                t("tabla.valor_final", moneda=moneda): dinero(sim[clave], moneda),
                t("tabla.rend_total"): pct(r, 1, True),
                t("tabla.rend_real"): pct(rr, 1, True),
                t("tabla.vs_inflacion"): (
                    (t("tabla.gana") if (rr or 0) > 0 else t("tabla.pierde"))
                    if rr is not None
                    else "—"
                ),
                t("tabla.vs_cetes"): (
                    (t("tabla.gana") if r > rt_cetes else t("tabla.pierde"))
                    if (rt_cetes is not None and r is not None)
                    else "—"
                ),
            }
        )
    st.dataframe(pd.DataFrame(filas), hide_index=True, width="stretch")
    if comparacion is not None and moneda != "MXN":
        nota(t("sim.nota_monedas"), "info")

    with st.expander(t("sim.supuestos"), icon=":material/info:"):
        supuestos = sim.get("supuestos", "")
        traducido = traducir_api(supuestos)
        st.write(traducido if traducido != supuestos else nota_servicio_es(supuestos))
        st.caption(t("sim.id", id=sim["id"]))

st.page_link(
    "paginas/4_Asistente_IA.py",
    label=t("basico.sim.asistente") if BASICO else t("sim.ir_asistente"),
    icon=":material/forum:",
)
