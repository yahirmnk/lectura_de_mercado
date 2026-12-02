"""Comparador: varios instrumentos lado a lado y mapa riesgo-rendimiento (K-Means).

Admite el mismo horizonte que el Simulador (largo o corto plazo); un horizonte corto no
disponible se muestra con una nota amable. Las acciones individuales solo tienen largo plazo:
en corto plazo se omiten con una nota. Si hay acciones, se muestra una vez la nota de sesgo de
supervivencia arriba de los resultados.
"""

import streamlit as st

from app.components import api
from app.components.formato import (
    TIPOS,
    dinero,
    es_accion,
    filtrar_instrumentos,
    horizonte_permitido,
    instrumento_disponible,
    kmeans_vigente,
    meses_texto,
    moneda_simulacion,
    nombre_perfil,
    nombre_tipo,
    pct,
    pct_flecha,
    perfil_texto,
    perfiles_catalogo,
    plazo_texto,
    resumen_simulaciones,
    sugerencia_referencia,
    texto_sesgo,
)
from app.components.graficas import (
    composicion_perfiles,
    leyenda_perfiles,
    mapa_riesgo,
    rango_escenarios,
)
from app.components.pagina import (
    ayuda_basica,
    cargar,
    detener_con_error,
    es_basico,
    filtros_laterales,
    iniciar,
)
from app.components.theme import grafica, kpi, nota, nota_servicio_es, seccion
from app.i18n import nombre_instrumento, t

PREDETERMINADOS = ["SPY", "QQQ", "CETES28"]
ORDENES = ("p50", "prob", "p10")

iniciar(t("comp.subtitulo"))
BASICO = es_basico()
catalogo_completo = cargar(api.instrumentos)
catalogo = [i for i in catalogo_completo if instrumento_disponible(i)] or catalogo_completo
no_disponibles = [i["clave"] for i in catalogo_completo if i not in catalogo]
por_clave = {i["clave"]: i for i in catalogo}

# --- Filtros (el Modo básico los oculta) ---
if BASICO:
    perfiles, tipos, orden = [], [], ORDENES[0]
else:
    with st.sidebar:
        filtros_laterales(t("comp.filtros"))
        perfiles = st.multiselect(
            t("filtro.perfil"),
            perfiles_catalogo(catalogo),
            default=[],
            format_func=nombre_perfil,
            placeholder=t("filtro.perfil_todos"),
            key="comp_perfiles",
        )
        tipos = st.multiselect(
            t("filtro.tipo"),
            [t_ for t_ in TIPOS if any(i.get("tipo") == t_ for i in catalogo)] or list(TIPOS),
            default=[],
            format_func=nombre_tipo,
            placeholder=t("filtro.tipo_todos"),
            key="comp_tipos",
        )
        if no_disponibles:
            st.caption(t("filtro.no_disponibles", claves=", ".join(no_disponibles)))
        orden = st.radio(
            t("comp.orden"),
            ORDENES,
            index=0,
            format_func=lambda o: t(f"comp.orden.{o}"),
            key="comp_orden",
        )

disponibles = filtrar_instrumentos(catalogo, perfiles, tipos)
if not disponibles:
    nota(t("comp.ninguno"), "aviso")
    st.stop()
claves_disp = [i["clave"] for i in disponibles]

estado = st.session_state.setdefault(
    "comparador", {"monto": 10_000.0, "plazo": 5.0, "instrumentos": PREDETERMINADOS}
)
estado.setdefault("horizonte", api.HORIZONTE_LARGO)
horizontes = {h["clave"]: h for h in api.horizontes()}
if estado["horizonte"] not in horizontes:
    estado["horizonte"] = api.HORIZONTE_LARGO
if BASICO:  # en Modo básico solo largo plazo
    horizonte = api.HORIZONTE_LARGO
    ayuda_basica(t("basico.comp.pasos"))
else:
    if "horizonte_comparador" not in st.session_state:  # restaura la elección al volver
        st.session_state["horizonte_comparador"] = estado["horizonte"]
    horizonte = st.radio(
        t("sim.horizonte"),
        list(horizontes),
        key="horizonte_comparador",
        horizontal=True,
        format_func=lambda c: (
            horizontes[c]["etiqueta"]
            + ("" if horizontes[c]["disponible"] else t("sim.proximamente"))
        ),
    )
estado["horizonte"] = horizonte
info_h = horizontes[horizonte]
corto = horizonte != api.HORIZONTE_LARGO
corto_no_disponible = not info_h["disponible"]
if corto_no_disponible:
    nota(
        t("comp.corto_usa_largo", motivo=api.motivo_corto()),
        "info",
        t("sim.aun_no_disp", h=info_h["etiqueta"]),
    )
    horizonte, corto = api.HORIZONTE_LARGO, False


def _etiqueta_opcion(c: str) -> str:
    """'SPY · ETF que replica el S&P 500' (+ « · Acción individual» en acciones)."""
    inst = por_clave[c]
    extra = t("inst.sufijo_accion") if es_accion(inst) else ""
    return f"{c} · {nombre_instrumento(inst.get('nombre', ''))}{extra}"


with st.form("form_comparador", border=False):
    f1, f2, f3, f4 = st.columns([2.6, 1.2, 1.5, 1], vertical_alignment="bottom")
    with f1:
        elegidos = st.multiselect(
            t("basico.comp.instrumentos") if BASICO else t("comp.instrumentos"),
            claves_disp,
            default=[c for c in estado["instrumentos"] if c in claves_disp] or claves_disp[:3],
            format_func=_etiqueta_opcion,
            max_selections=6,
            help=t("basico.comp.instrumentos_ayuda") if BASICO else None,
        )
    with f2:
        monto = st.number_input(
            t("comp.monto"),
            100.0,
            100_000_000.0,
            float(estado["monto"]),
            1_000.0,
            format="%.0f",
            help=t("basico.sim.monto_ayuda") if BASICO else None,
        )
    with f3:
        if corto:
            st.text_input(
                t("sim.plazo_fijo"),
                value=meses_texto(info_h["meses"]),
                disabled=True,
                key=f"plazo_fijo_comp_{horizonte}",
            )
            plazo = float(estado["plazo"])
        else:
            plazo = st.slider(
                t("basico.sim.plazo") if BASICO else t("sim.plazo"),
                1.0,
                30.0,
                float(estado["plazo"]),
                1.0 if BASICO else 0.5,
                format="%.0f" if BASICO else "%.1f",
                help=t("basico.sim.plazo_ayuda") if BASICO else None,
            )
    with f4:
        enviado = st.form_submit_button(
            t("basico.comp.comparar") if BASICO else t("comp.comparar"),
            icon=":material/compare_arrows:",
            type="primary",
            width="stretch",
        )
if enviado:
    estado.update(monto=monto, plazo=plazo, instrumentos=elegidos)

seleccion = [c for c in estado["instrumentos"] if c in claves_disp]
if corto:  # las acciones solo tienen largo plazo: se omiten con una nota amable
    omitidas = [c for c in seleccion if not horizonte_permitido(por_clave.get(c), horizonte)]
    if omitidas:
        nota(
            t("comp.omitidas", claves=", ".join(omitidas)),
            "info",
            t("comp.omitidas_t"),
        )
        seleccion = [c for c in seleccion if c not in omitidas]
acciones_sel = [c for c in seleccion if es_accion(por_clave.get(c))]
if not seleccion:
    nota(t("comp.elige"), "info")
else:
    with st.spinner(t("comp.simulando")):
        if corto:
            try:
                sims = [
                    api.simular_en_sesion(estado["monto"], estado["plazo"], c, horizonte)
                    for c in seleccion
                ]
            except api.ErrorAPI as exc:
                if exc.codigo is None:
                    detener_con_error(exc.mensaje)
                nota(
                    t("sim.corto_fallo", motivo=api.motivo_corto(), h=info_h["etiqueta"]),
                    "info",
                    t("sim.corto_no_disp_t"),
                )
                st.stop()
        else:
            sims = [
                cargar(api.simular_en_sesion, estado["monto"], estado["plazo"], c)
                for c in seleccion
            ]
    llave = {
        "p50": lambda s: -(s.get("rendimiento_total") or {}).get("p50", 0),
        "prob": lambda s: s["prob_perdida"],
        "p10": lambda s: -(s.get("rendimiento_total") or {}).get("p10", 0),
    }[orden]
    sims = sorted(sims, key=llave)

    if acciones_sel:  # una sola vez, arriba de los resultados
        sims_accion = [s for s in sims if s["instrumento"] in acciones_sel]
        textos = {texto_sesgo(s, por_clave.get(s["instrumento"])) for s in sims_accion}
        monedas = [moneda_simulacion(s, por_clave.get(s["instrumento"])) for s in sims_accion]
        sugerencia = sugerencia_referencia([s["instrumento"] for s in sims_accion], monedas)
        texto = textos.pop() if len(textos) == 1 else t("sesgo.predeterminada")
        nota(f"{texto}\n{sugerencia}", "aviso", t("comp.titulo_sesgo"), destacada=True)

    plazo_txt = meses_texto(info_h["meses"]) if corto else plazo_texto(float(estado["plazo"]))
    seccion(
        t("comp.lado", monto=f"{estado['monto']:,.0f}", plazo=plazo_txt)
        + (t("comp.corto_sufijo") if corto else "")
    )
    columnas = st.columns(len(sims))
    for col, s in zip(columnas, sims, strict=True):
        moneda = moneda_simulacion(s, por_clave.get(s["instrumento"]))
        rt50 = (s.get("rendimiento_total") or {}).get("p50")
        perfil = perfil_texto(por_clave.get(s["instrumento"], {}).get("perfil_riesgo"))
        with col:
            kpi(
                f"{s['instrumento']} · {perfil}"
                + (t("comp.accion") if es_accion(por_clave.get(s["instrumento"])) else ""),
                dinero(s["p50"], moneda),
                t("comp.kpi_delta", v=pct_flecha(rt50), p=pct(s["prob_perdida"], 0)),
                (rt50 or 0) >= 0,
            )

    grafica(rango_escenarios(sims))

    if not BASICO:  # tabla detallada solo en Modo profesional
        tabla = resumen_simulaciones(sims, por_clave)
        col_moneda = t("col.moneda")
        for c in ("P10", "P50", "P90"):
            tabla[c] = [dinero(v, m) for v, m in zip(tabla[c], tabla[col_moneda], strict=True)]
        for c in ("col.rend_p10", "col.rend_p50", "col.rend_p90", "col.anual_p50"):
            tabla[t(c)] = [pct_flecha(v) for v in tabla[t(c)]]
        tabla[t("col.prob_perdida")] = [pct(v, 0) for v in tabla[t("col.prob_perdida")]]
        st.dataframe(tabla, hide_index=True, width="stretch")
        if len(set(tabla[col_moneda])) > 1:
            nota(
                t("comp.mezcla") + (t("comp.mezcla_acciones") if acciones_sel else ""),
                "aviso",
            )

# --- Mapa riesgo-rendimiento y K-Means (solo Modo profesional) ---
if not BASICO:
    seccion(t("comp.mapa"))
    izq, der = st.columns([1.6, 1], gap="medium")
    with izq:
        grafica(mapa_riesgo(disponibles))
    with der:
        try:
            km, _ = kmeans_vigente(api.metricas_modelo())
        except api.ErrorAPI:
            km = {}
        if km and (km.get("k_elegido") or km.get("asignacion")):
            nota(
                t(
                    "comp.km_nota",
                    k=km.get("k_elegido"),
                    just=nota_servicio_es(km.get("justificacion") or ""),
                ),
                "info",
                t("comp.km_t"),
            )
            if km.get("advertencia"):
                nota(nota_servicio_es(str(km["advertencia"])), "aviso", t("comp.km_adv"))
            grafica(composicion_perfiles(km.get("asignacion") or [], claves_disp))
        else:
            nota(t("comp.km_no"), "aviso")
    nota(t("comp.mapa_nota", leyenda=leyenda_perfiles(perfiles_catalogo(disponibles))), "info")
