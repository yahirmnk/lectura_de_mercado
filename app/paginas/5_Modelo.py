"""Modelo: métricas vs baseline, validación walk-forward, SHAP, corto plazo (1 y 3 meses),
acciones individuales y K-Means (para el jurado).

Las secciones `acciones` y `kmeans_acciones` de /modelo/metricas son opcionales: con la API
anterior la página muestra lo de antes (K-Means de v2, sin la sección de acciones).

Las conclusiones y justificaciones que redacta el servicio llegan en español; en inglés se
muestran tal cual con la nota «(service-generated text, in Spanish)».
"""

import pandas as pd
import streamlit as st

from app.components import api
from app.components.formato import (
    COBERTURA_NOMINAL,
    fecha_texto,
    kmeans_df,
    kmeans_vigente,
    lectura_acciones,
    mejor_en,
    nombre_metrica,
    normalizar_kmeans,
    notas_texto,
    numero,
    pct,
    perfil_texto,
    tabla_acciones_test,
    tabla_acciones_validacion,
    tabla_modelo_vs_baseline,
)
from app.components.graficas import (
    barras_modelo_baseline,
    cobertura,
    kmeans_metricas,
    shap_barras,
)
from app.components.pagina import cargar, filtros_laterales, iniciar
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

GRUPOS = ("global", "^GSPC", "^IXIC")
PINBALL = {"pinball_q10": "P10", "pinball_q50": "P50", "pinball_q90": "P90"}
VARIABLES_DESCRITAS = (
    "fix_ret_12m",
    "us10y",
    "cetes28",
    "spread_mx_us",
    "inflacion_anual",
    "fed_funds",
    "tasa_real_mx",
    "inflacion_mensual",
    "vix",
    "ret_1m",
    "dist_sma50",
    "drawdown_max",
)


def nombre_grupo(grupo: str) -> str:
    """'global' → 'Global (ambos índices)'."""
    return t(f"mod.grupo.{grupo}") if grupo in GRUPOS else grupo


def descripcion_variable(variable: str) -> str:
    """Descripción en lenguaje sencillo de una variable del modelo."""
    return t(f"var.{variable}") if variable in VARIABLES_DESCRITAS else t("mod.var_tecnica")


def tabla_formateada(df: pd.DataFrame) -> pd.DataFrame:
    """Redondea las columnas numéricas para mostrarlas (la cobertura va en %)."""
    df = df.copy()
    col_metrica = t("col.metrica")
    cobertura_txt = nombre_metrica("cobertura_p10_p90")
    for col in (t("col.modelo"), t("col.baseline")):
        df[col] = [
            pct(v, 1) if m == cobertura_txt else numero(v, 4)
            for v, m in zip(df[col], df[col_metrica], strict=True)
        ]
    return df


iniciar(t("mod.subtitulo"))
m = cargar(api.metricas_modelo)
metricas_test = m.get("metricas_test") or {}
km, km_nuevo = kmeans_vigente(m)
km_previo = normalizar_kmeans(m.get("kmeans"))
acciones = m.get("acciones") if isinstance(m.get("acciones"), dict) else {}
por_k = km.get("metricas_por_k") or []
ks = sorted(int(f["k"]) for f in por_k) or [2, 6]

# --- Filtros ---
with st.sidebar:
    filtros_laterales(t("mod.filtros"))
    grupo = st.selectbox(
        t("mod.indice"),
        [g for g in GRUPOS if g in (metricas_test.get("modelo") or {})] or ["global"],
        format_func=nombre_grupo,
        key="mod_grupo",
    )
    conjuntos_disp = sorted((m.get("comparacion_conjuntos") or {}).keys())
    conjuntos = st.multiselect(
        t("mod.conjuntos"), conjuntos_disp, default=conjuntos_disp, key="mod_conjuntos"
    )
    if min(ks) < max(ks):
        rango_k = st.slider(
            t("mod.rango_k"),
            min_value=min(ks),
            max_value=max(ks),
            value=(min(ks), max(ks)),
            key="mod_rango_k",
        )
    else:
        rango_k = (min(ks), max(ks))
    top_n = st.slider(t("mod.top_shap"), min_value=3, max_value=15, value=8, key="mod_top_n")

mod = (metricas_test.get("modelo") or {}).get(grupo) or {}
base = (metricas_test.get("baseline") or {}).get(grupo) or {}
periodo = m.get("periodo_test") or {}

# --- Lectura honesta ---
insignias(
    insignia(t("mod.b.produccion", v=m.get("version_produccion")), "sube"),
    insignia(t("mod.b.validas", v=m.get("version_evaluada")), "acento"),
    insignia(
        t("mod.b.test", a=fecha_texto(periodo.get("inicio")), b=fecha_texto(periodo.get("fin")))
    ),
    insignia(t("mod.b.objetivo", v=m.get("target") or "—")),
)
seccion(t("mod.pocas"))
nota(nota_servicio_es(m.get("conclusion", "")), "aviso", t("mod.lectura_t"))
nota(nota_servicio_es(m.get("nota", "")), "info", t("mod.nota_t"))

k1, k2, k3, k4 = st.columns(4)
for col, clave, titulo in (
    (k1, "pinball_media", t("mod.kpi.pinball")),
    (k2, "pinball_q10", t("mod.kpi.p10")),
    (k3, "pinball_q90", t("mod.kpi.p90")),
    (k4, "cobertura_p10_p90", t("mod.kpi.cob")),
):
    vm, vb = mod.get(clave), base.get(clave)
    veredicto = mejor_en(clave, vm, vb)
    es_cob = clave == "cobertura_p10_p90"
    with col:
        kpi(
            titulo,
            pct(vm, 1) if es_cob else numero(vm, 4),
            t("mod.kpi.delta", v=veredicto, b=pct(vb, 1) if es_cob else numero(vb, 4)),
            veredicto.startswith("▲"),
        )

with st.expander(t("mod.glosario_t"), expanded=False, icon=":material/menu_book:"):
    st.markdown(t("mod.glosario"))

# --- Métricas de test ---
seccion(t("mod.test_t", grupo=nombre_grupo(grupo)))
t1, t2 = st.columns([1.2, 1], gap="medium")
with t1:
    st.dataframe(
        tabla_formateada(tabla_modelo_vs_baseline(metricas_test, grupo)),
        hide_index=True,
        width="stretch",
    )
    st.caption(t("mod.leyenda_mejor"))
with t2:
    grafica(cobertura(mod, base))
grafica(
    barras_modelo_baseline(
        mod,
        base,
        PINBALL,
        t("mod.pinball_eje"),
    )
)

# --- Validación walk-forward ---
seccion(t("mod.wf_t"))
v1, v2 = st.columns([1.2, 1], gap="medium")
val = m.get("metricas_validacion") or {}
with v1:
    if val:
        tabla_val = tabla_modelo_vs_baseline(
            {
                "modelo": {"global": val.get("modelo") or {}},
                "baseline": {"global": val.get("baseline") or {}},
            }
        )
        st.dataframe(tabla_formateada(tabla_val), hide_index=True, width="stretch")
    else:
        nota(t("mod.sin_val"), "aviso")
with v2:
    nota(
        t("mod.wf_nota", criterio=nota_servicio_es(m.get("criterio_eleccion") or "—")),
        "info",
        t("mod.wf_t2"),
    )

if conjuntos:
    filas = []
    for nombre in conjuntos:
        c = (m.get("comparacion_conjuntos") or {}).get(nombre) or {}
        vm = (c.get("validacion_modelo") or {}).get("pinball_media")
        vb = (c.get("validacion_baseline") or {}).get("pinball_media")
        tm = (c.get("test_modelo") or {}).get("pinball_media")
        tb = (c.get("test_baseline") or {}).get("pinball_media")
        marca = t("mod.conj.elegido") if nombre == m.get("conjunto_elegido") else ""
        filas.append(
            {
                t("mod.conj.conjunto"): f"{nombre}{marca}",
                t("mod.conj.variables"): c.get("n_variables"),
                t("mod.conj.val_modelo"): numero(vm, 4),
                t("mod.conj.val_baseline"): numero(vb, 4),
                t("mod.conj.val_mejor"): mejor_en("pinball_media", vm, vb),
                t("mod.conj.test_modelo"): numero(tm, 4),
                t("mod.conj.test_baseline"): numero(tb, 4),
                t("mod.conj.test_mejor"): mejor_en("pinball_media", tm, tb),
            }
        )
    st.markdown(t("mod.conj.t"))
    st.dataframe(pd.DataFrame(filas), hide_index=True, width="stretch")
    st.caption(t("mod.conj.pie"))

# --- SHAP ---
seccion(t("mod.shap_t"))
s1, s2 = st.columns([1.6, 1], gap="medium")
shap_top = m.get("shap_top") or []
with s1:
    grafica(shap_barras(shap_top, top_n))
with s2:
    lineas = [
        f"- **{x['variable']}** · {descripcion_variable(x['variable'])}"
        f" ({x.get('proporcion', 0):.0%})"
        for x in shap_top[:top_n]
        if x.get("proporcion", 0) > 0
    ]
    nota(t("mod.shap_nota"), "info", t("mod.shap_leer"))
    st.markdown("\n".join(lineas) or t("mod.shap_sin"))

# --- Corto plazo (1 y 3 meses) ---
corto = m.get("corto") if isinstance(m.get("corto"), dict) else {}
horizontes_corto = corto.get("horizontes") or {}
if horizontes_corto:
    seccion(t("mod.corto_t"))
    insignias(
        insignia(t("mod.b.produccion", v=corto.get("version_produccion") or "—"), "sube"),
        insignia(t("mod.b.validas", v=corto.get("version_evaluada") or "—"), "acento"),
        insignia(t("mod.corto_b")),
    )
    filas_corto = []
    for etiqueta, h in horizontes_corto.items():
        for quien in ("modelo", "baseline"):
            prueba = ((h.get("test") or {}).get(quien) or {}).get("global") or {}
            v = ((h.get("validacion") or {}).get(quien) or {}).get("global") or {}
            filas_corto.append(
                {
                    t("mod.corto.horizonte"): etiqueta,
                    t("mod.corto.alternativa"): t(f"col.{quien}"),
                    t("mod.corto.pinball"): numero(prueba.get("pinball_media"), 4),
                    t("mod.corto.cob_test"): pct(prueba.get("cobertura_p10_p90"), 1),
                    t("mod.corto.cob_val"): pct(v.get("cobertura_p10_p90"), 1),
                    t("mod.corto.rmse"): numero(prueba.get("rmse_log"), 4),
                    t("mod.corto.r2"): numero(prueba.get("r2_log"), 3),
                }
            )
    c1, c2 = st.columns([1.4, 1], gap="medium")
    with c1:
        st.dataframe(pd.DataFrame(filas_corto), hide_index=True, width="stretch")
        st.caption(
            t(
                "mod.corto.pie",
                cob=f"{COBERTURA_NOMINAL:.0%}",
                lista=", ".join(
                    f"{e} → {h.get('conjunto_elegido')}" for e, h in horizontes_corto.items()
                ),
            )
        )
    with c2:
        for etiqueta, h in horizontes_corto.items():
            prueba = h.get("test") or {}
            pm = ((prueba.get("modelo") or {}).get("global") or {}).get("pinball_media")
            pb = ((prueba.get("baseline") or {}).get("global") or {}).get("pinball_media")
            veredicto = mejor_en("pinball_media", pm, pb)
            kpi(
                t("mod.corto.kpi", e=etiqueta),
                numero(pm, 4),
                t("mod.kpi.delta", v=veredicto, b=numero(pb, 4)),
                veredicto.startswith("▲"),
            )
    for h in horizontes_corto.values():
        if h.get("conclusion"):
            nota(
                nota_servicio_es(h["conclusion"]),
                "aviso",
                t("mod.corto.lectura", d=h.get("dias")),
            )
    if corto.get("nota_mediana"):
        nota(nota_servicio_es(corto["nota_mediana"]), "aviso", t("mod.corto.mediana"))
    if corto.get("nota_produccion"):
        nota(nota_servicio_es(corto["nota_produccion"]), "info", t("mod.corto.version"))

# --- Acciones individuales ---
if acciones:
    seccion(t("mod.acc_t"))
    periodo_acc = acciones.get("periodo_test") or {}
    insignias(
        insignia(t("mod.acc.version", v=acciones.get("version") or "—"), "acento"),
        insignia(t("mod.acc.solo_largo")),
        insignia(
            t(
                "mod.b.test",
                a=fecha_texto(periodo_acc.get("inicio")),
                b=fecha_texto(periodo_acc.get("fin")),
            )
        ),
        insignia(t("mod.acc.sesgo"), "aviso"),
    )
    lectura = lectura_acciones(acciones)
    if lectura:
        nota("\n".join(lectura), "aviso", t("mod.acc.lectura"))
    a1, a2 = st.columns([1.3, 1], gap="medium")
    with a1:
        tabla_val_acc = tabla_acciones_validacion(acciones)
        st.markdown(t("mod.acc.val_t"))
        if tabla_val_acc.empty:
            nota(t("mod.acc.sin_val"), "aviso")
        else:
            st.dataframe(tabla_val_acc, hide_index=True, width="stretch")
            st.caption(t("mod.acc.val_pie"))
    with a2:
        nota(t("mod.acc.como"), "info", t("mod.acc.como_t"))
    tabla_test_acc = tabla_acciones_test(acciones)
    st.markdown(t("mod.acc.test_t"))
    if tabla_test_acc.empty:
        nota(t("mod.acc.sin_test"), "aviso")
    else:
        st.dataframe(tabla_test_acc, hide_index=True, width="stretch")
        st.caption(t("mod.acc.test_pie"))
    for texto in notas_texto(acciones.get("notas")):
        nota(nota_servicio_es(texto), "info")

# --- K-Means ---
seccion(t("mod.km_t") + (t("mod.km_con") if km_nuevo else ""))
k_opt = km.get("k_optimo_metricas")
k_fijado = k_opt is not None and k_opt != km.get("k_elegido")
if km_nuevo:
    lista_insignias = [
        insignia(t("mod.km.vigente", v=km.get("version") or t("mod.km.con_acciones")), "acento"),
        insignia(
            t("mod.km.k", k=km.get("k_elegido") or "—") + (t("mod.km.fijado") if k_fijado else "")
        ),
    ]
    if k_fijado:
        lista_insignias.append(insignia(t("mod.km.optimo", k=k_opt), "aviso"))
    lista_insignias.append(insignia(t("mod.km.anterior", k=km_previo.get("k_elegido") or "—")))
    insignias(*lista_insignias)
    nota(
        nota_servicio_es(str(km.get("advertencia") or "")) or t("mod.km.cambio"),
        "info" if k_fijado else "aviso",
        t("mod.km.porque", k=km.get("k_elegido")) if k_fijado else t("comp.km_adv"),
    )
dfk = kmeans_df(por_k, *rango_k)
grafica(kmeans_metricas(dfk, km.get("k_elegido"), k_opt))
if k_fijado:
    st.caption(t("mod.km.pie", k=km.get("k_elegido"), o=k_opt))
q1, q2 = st.columns([1.2, 1], gap="medium")
with q1:
    if not dfk.empty:
        vista = dfk.rename(
            columns={
                "k": "k",
                "inercia": t("mod.km.inercia"),
                "silueta": t("mod.km.silueta"),
                "davies_bouldin": t("mod.km.db"),
            }
        )
        vista.insert(
            1,
            t("mod.km.elegido"),
            [
                t("mod.km.usado")
                if k == km.get("k_elegido")
                else (t("mod.km.optimo_c") if k == k_opt else "")
                for k in vista["k"]
            ],
        )
        st.dataframe(vista.round(3), hide_index=True, width="stretch")
with q2:
    nota(
        t(
            "mod.km.nota",
            just=nota_servicio_es(km.get("justificacion") or ""),
            vars=", ".join(km.get("variables") or []),
        ),
        "info",
        t("mod.km.elegido_t", k=km.get("k_elegido")),
    )

asign = km.get("asignacion") or []
if asign:
    tabla_a = pd.DataFrame(asign)
    columnas = [
        c
        for c in ("instrumento", "perfil", "rendimiento_anual", "volatilidad_anual", "sharpe")
        if c in tabla_a
    ]
    tabla_a = tabla_a[columnas].copy()
    if "perfil" in tabla_a:
        tabla_a["perfil"] = [
            perfil_texto(p) if isinstance(p, str) else "—" for p in tabla_a["perfil"]
        ]
    for c in ("rendimiento_anual", "volatilidad_anual"):
        if c in tabla_a:
            tabla_a[c] = [pct(v, 1) for v in tabla_a[c]]
    if "sharpe" in tabla_a:
        tabla_a["sharpe"] = [numero(v, 2) for v in tabla_a["sharpe"]]
    tabla_a = tabla_a.rename(
        columns={
            "instrumento": t("mod.km.col.instrumento"),
            "perfil": t("mod.km.col.perfil"),
            "rendimiento_anual": t("mod.km.col.rend"),
            "volatilidad_anual": t("mod.km.col.vol"),
            "sharpe": t("mod.km.col.sharpe"),
        }
    )
    st.dataframe(tabla_a, hide_index=True, width="stretch")

if km_nuevo and (km_previo.get("metricas_por_k") or km_previo.get("asignacion")):
    with st.expander(t("mod.km.previo", k=km_previo.get("k_elegido")), icon=":material/history:"):
        dfp = kmeans_df(km_previo.get("metricas_por_k") or [], 1, 100)
        if not dfp.empty:
            st.dataframe(dfp.round(3), hide_index=True, width="stretch")
        previos = [
            {
                t("mod.km.col.instrumento"): a.get("instrumento"),
                t("mod.km.col.perfil_ant"): perfil_texto(a.get("perfil")),
            }
            for a in km_previo.get("asignacion") or []
        ]
        if previos:
            st.dataframe(pd.DataFrame(previos), hide_index=True, width="stretch")
        st.caption(nota_servicio_es(km_previo.get("justificacion") or ""))

st.caption(t("mod.cob_pie", cob=f"{COBERTURA_NOMINAL:.0%}"))
aviso()
