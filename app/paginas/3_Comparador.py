"""Comparador: varios instrumentos lado a lado y mapa riesgo-rendimiento (K-Means).

Admite el mismo horizonte que el Simulador (largo o corto plazo); un horizonte corto no
disponible se muestra con una nota amable. Las acciones individuales solo tienen largo plazo:
en corto plazo se omiten con una nota. Si hay acciones, se muestra una vez la nota de sesgo de
supervivencia arriba de los resultados.
"""

import streamlit as st

from app.components import api
from app.components.formato import (
    NOTA_SESGO_PREDETERMINADA,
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
    pct,
    pct_flecha,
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
from app.components.pagina import cargar, detener_con_error, iniciar
from app.components.theme import aviso, kpi, nota, seccion

PREDETERMINADOS = ["SPY", "QQQ", "CETES28"]
TITULO_SESGO = "Acciones individuales · sesgo de supervivencia y riesgo concentrado"

iniciar("Comparador · mismos monto y plazo, distintos instrumentos")
catalogo_completo = cargar(api.instrumentos)
catalogo = [i for i in catalogo_completo if instrumento_disponible(i)] or catalogo_completo
no_disponibles = [i["clave"] for i in catalogo_completo if i not in catalogo]
por_clave = {i["clave"]: i for i in catalogo}

# --- Filtros ---
with st.sidebar:
    st.markdown('<div class="pa-section">// Filtros · Comparador</div>', unsafe_allow_html=True)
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
    orden = st.radio(
        "Ordenar resultados por",
        ["Central (P50)", "Probabilidad de pérdida", "Pesimista (P10)"],
        index=0,
    )

disponibles = filtrar_instrumentos(catalogo, perfiles, tipos)
if not disponibles:
    nota("Ningún instrumento cumple los filtros elegidos. Quita alguno para continuar.", "aviso")
    aviso()
    st.stop()
claves_disp = [i["clave"] for i in disponibles]

estado = st.session_state.setdefault(
    "comparador", {"monto": 10_000.0, "plazo": 5.0, "instrumentos": PREDETERMINADOS}
)
estado.setdefault("horizonte", api.HORIZONTE_LARGO)
horizontes = {h["clave"]: h for h in api.horizontes()}
if estado["horizonte"] not in horizontes:
    estado["horizonte"] = api.HORIZONTE_LARGO
if "horizonte_comparador" not in st.session_state:  # restaura la elección al volver
    st.session_state["horizonte_comparador"] = estado["horizonte"]
horizonte = st.radio(
    "Horizonte de la proyección",
    list(horizontes),
    key="horizonte_comparador",
    horizontal=True,
    format_func=lambda c: (
        horizontes[c]["etiqueta"] + ("" if horizontes[c]["disponible"] else " · próximamente")
    ),
)
estado["horizonte"] = horizonte
info_h = horizontes[horizonte]
corto = horizonte != api.HORIZONTE_LARGO
corto_no_disponible = not info_h["disponible"]
if corto_no_disponible:
    nota(
        f"{api.MOTIVO_CORTO_NO_DISPONIBLE} Mientras tanto, la comparación usa el largo plazo.",
        "info",
        f"{info_h['etiqueta']} · aún no disponible",
    )
    horizonte, corto = api.HORIZONTE_LARGO, False

with st.form("form_comparador", border=False):
    f1, f2, f3, f4 = st.columns([2.6, 1.2, 1.5, 0.9], vertical_alignment="bottom")
    with f1:
        elegidos = st.multiselect(
            "Instrumentos a comparar",
            claves_disp,
            default=[c for c in estado["instrumentos"] if c in claves_disp] or claves_disp[:3],
            format_func=lambda c: (
                f"{c} · {por_clave[c].get('nombre', '')}"
                + (" · Acción individual" if es_accion(por_clave[c]) else "")
            ),
            max_selections=6,
        )
    with f2:
        monto = st.number_input(
            "Monto", 100.0, 100_000_000.0, float(estado["monto"]), 1_000.0, format="%.0f"
        )
    with f3:
        if corto:
            st.text_input(
                "Plazo (fijo en corto plazo)",
                value=meses_texto(info_h["meses"]),
                disabled=True,
                key=f"plazo_fijo_comp_{horizonte}",
            )
            plazo = float(estado["plazo"])
        else:
            plazo = st.slider("Plazo (años)", 1.0, 30.0, float(estado["plazo"]), 0.5, format="%.1f")
    with f4:
        enviado = st.form_submit_button("▶ Comparar", width="stretch")
if enviado:
    estado.update(monto=monto, plazo=plazo, instrumentos=elegidos)

seleccion = [c for c in estado["instrumentos"] if c in claves_disp]
if corto:  # las acciones solo tienen largo plazo: se omiten con una nota amable
    omitidas = [c for c in seleccion if not horizonte_permitido(por_clave.get(c), horizonte)]
    if omitidas:
        nota(
            f"Las acciones individuales solo tienen proyección de largo plazo; se omiten de "
            f"esta comparación de corto plazo: {', '.join(omitidas)}. Elige el largo plazo "
            "para verlas junto a los demás instrumentos.",
            "info",
            "Acciones · solo largo plazo",
        )
        seleccion = [c for c in seleccion if c not in omitidas]
acciones_sel = [c for c in seleccion if es_accion(por_clave.get(c))]
if not seleccion:
    nota("Elige al menos un instrumento y presiona «Comparar».", "info")
else:
    with st.spinner("Simulando escenarios de cada instrumento…"):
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
                    f"{api.MOTIVO_CORTO_NO_DISPONIBLE} Por ahora el servicio no pudo calcular "
                    f"«{info_h['etiqueta']}»; prueba con el largo plazo.",
                    "info",
                    "Corto plazo · aún no disponible",
                )
                aviso()
                st.stop()
        else:
            sims = [
                cargar(api.simular_en_sesion, estado["monto"], estado["plazo"], c)
                for c in seleccion
            ]
    llave = {
        "Central (P50)": lambda s: -(s.get("rendimiento_total") or {}).get("p50", 0),
        "Probabilidad de pérdida": lambda s: s["prob_perdida"],
        "Pesimista (P10)": lambda s: -(s.get("rendimiento_total") or {}).get("p10", 0),
    }[orden]
    sims = sorted(sims, key=llave)

    if acciones_sel:  # una sola vez, arriba de los resultados
        sims_accion = [s for s in sims if s["instrumento"] in acciones_sel]
        textos = {texto_sesgo(s, por_clave.get(s["instrumento"])) for s in sims_accion}
        monedas = [moneda_simulacion(s, por_clave.get(s["instrumento"])) for s in sims_accion]
        sugerencia = sugerencia_referencia([s["instrumento"] for s in sims_accion], monedas)
        texto = textos.pop() if len(textos) == 1 else NOTA_SESGO_PREDETERMINADA
        nota(f"{texto}\n{sugerencia}", "aviso", TITULO_SESGO, destacada=True)

    plazo_txt = meses_texto(info_h["meses"]) if corto else plazo_texto(float(estado["plazo"]))
    seccion(
        f"Lado a lado · monto {estado['monto']:,.0f} · {plazo_txt}"
        + (" · corto plazo" if corto else "")
    )
    columnas = st.columns(len(sims))
    for col, s in zip(columnas, sims, strict=True):
        moneda = moneda_simulacion(s, por_clave.get(s["instrumento"]))
        rt50 = (s.get("rendimiento_total") or {}).get("p50")
        perfil = por_clave.get(s["instrumento"], {}).get("perfil_riesgo") or "—"
        with col:
            kpi(
                f"{s['instrumento']} · {perfil}"
                + (" · acción" if es_accion(por_clave.get(s["instrumento"])) else ""),
                dinero(s["p50"], moneda),
                f"{pct_flecha(rt50)} central · prob. pérdida {pct(s['prob_perdida'], 0)}",
                (rt50 or 0) >= 0,
            )

    st.write("")
    st.plotly_chart(rango_escenarios(sims), width="stretch")

    tabla = resumen_simulaciones(sims, por_clave)
    for c in ("P10", "P50", "P90"):
        tabla[c] = [dinero(v, m) for v, m in zip(tabla[c], tabla["Moneda"], strict=True)]
    for c in ("Rend. P10", "Rend. P50", "Rend. P90", "Anual P50"):
        tabla[c] = [pct_flecha(v) for v in tabla[c]]
    tabla["Prob. pérdida"] = [pct(v, 0) for v in tabla["Prob. pérdida"]]
    st.dataframe(tabla, hide_index=True, width="stretch")
    if len(set(tabla["Moneda"])) > 1:
        nota(
            "Mezclas instrumentos en dólares (USD) y en pesos (MXN): compáralos por el "
            "rendimiento en porcentaje, no por el valor final. Los índices y ETFs no incluyen "
            "dividendos ni el efecto del tipo de cambio."
            + (
                " Los precios de las acciones sí incluyen dividendos reinvertidos."
                if acciones_sel
                else ""
            ),
            "aviso",
        )

# --- Mapa riesgo-rendimiento ---
seccion("Mapa riesgo-rendimiento · perfiles por K-Means")
izq, der = st.columns([1.6, 1])
with izq:
    st.plotly_chart(mapa_riesgo(disponibles), width="stretch")
with der:
    try:
        km, _ = kmeans_vigente(api.metricas_modelo())
    except api.ErrorAPI:
        km = {}
    if km and (km.get("k_elegido") or km.get("asignacion")):
        nota(
            f"Se agruparon ventanas móviles de 3 años de cada instrumento con K-Means "
            f"(k = {km.get('k_elegido')}) usando rendimiento, volatilidad, caída máxima y "
            f"Sharpe. {km.get('justificacion') or ''}",
            "info",
            "¿Cómo se obtiene el perfil?",
        )
        if km.get("advertencia"):
            nota(str(km["advertencia"]), "aviso", "Advertencia del agrupamiento")
        st.plotly_chart(
            composicion_perfiles(km.get("asignacion") or [], claves_disp), width="stretch"
        )
    else:
        nota("Las métricas del agrupamiento no están disponibles en este momento.", "aviso")
nota(
    "Cada punto es un instrumento: más a la derecha = más volátil (más riesgo); más arriba = "
    "más rendimiento histórico. El color y la forma indican el perfil: "
    f"{leyenda_perfiles(perfiles_catalogo(disponibles))}. Rendimientos pasados no garantizan "
    "rendimientos futuros.",
    "info",
)
aviso()
