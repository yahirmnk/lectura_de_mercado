"""Modelo: métricas vs baseline, validación walk-forward, SHAP, corto plazo (1 y 3 meses),
acciones individuales y K-Means (para el jurado).

Las secciones `acciones` y `kmeans_acciones` de /modelo/metricas son opcionales: con la API
anterior la página muestra lo de antes (K-Means de v2, sin la sección de acciones).
"""

import pandas as pd
import streamlit as st

from app.components import api
from app.components.formato import (
    COBERTURA_NOMINAL,
    kmeans_df,
    kmeans_vigente,
    lectura_acciones,
    mejor_en,
    normalizar_kmeans,
    notas_texto,
    numero,
    pct,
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
from app.components.pagina import cargar, iniciar
from app.components.theme import aviso, insignia, kpi, nota, seccion

GRUPOS = {"global": "Global (ambos índices)", "^GSPC": "S&P 500", "^IXIC": "Nasdaq"}
PINBALL = {"pinball_q10": "P10", "pinball_q50": "P50", "pinball_q90": "P90"}
DESCRIPCION_VARIABLES = {
    "fix_ret_12m": "Cambio del tipo de cambio peso-dólar en 12 meses",
    "us10y": "Tasa del bono a 10 años de EUA",
    "cetes28": "Tasa de CETES 28",
    "spread_mx_us": "Diferencial de tasas México − EUA",
    "inflacion_anual": "Inflación anual de México",
    "fed_funds": "Tasa de fondos federales de EUA",
    "tasa_real_mx": "Tasa real de México (CETES − inflación)",
    "inflacion_mensual": "Inflación mensual de México",
    "vix": "Índice de volatilidad del mercado",
    "ret_1m": "Rendimiento del último mes",
    "dist_sma50": "Distancia a la media móvil de 50 días",
    "drawdown_max": "Caída desde el máximo",
}


def tabla_formateada(df: pd.DataFrame) -> pd.DataFrame:
    """Redondea las columnas numéricas para mostrarlas."""
    df = df.copy()
    for col in ("Modelo", "Baseline"):
        df[col] = [
            pct(v, 1) if m.startswith("Cobertura") else numero(v, 4)
            for v, m in zip(df[col], df["Métrica"], strict=True)
        ]
    return df


iniciar("Cómo se construyó y evaluó el modelo · transparencia para el jurado")
m = cargar(api.metricas_modelo)
metricas_test = m.get("metricas_test") or {}
km, km_nuevo = kmeans_vigente(m)
km_previo = normalizar_kmeans(m.get("kmeans"))
acciones = m.get("acciones") if isinstance(m.get("acciones"), dict) else {}
por_k = km.get("metricas_por_k") or []
ks = sorted(int(f["k"]) for f in por_k) or [2, 6]

# --- Filtros ---
with st.sidebar:
    st.markdown('<div class="pa-section">// Filtros · Modelo</div>', unsafe_allow_html=True)
    grupo = st.selectbox(
        "Índice evaluado",
        [g for g in GRUPOS if g in (metricas_test.get("modelo") or {})] or ["global"],
        format_func=GRUPOS.get,
    )
    conjuntos_disp = sorted((m.get("comparacion_conjuntos") or {}).keys())
    conjuntos = st.multiselect("Conjuntos de variables", conjuntos_disp, default=conjuntos_disp)
    if min(ks) < max(ks):
        rango_k = st.slider(
            "Rango de k (K-Means)",
            min_value=min(ks),
            max_value=max(ks),
            value=(min(ks), max(ks)),
        )
    else:
        rango_k = (min(ks), max(ks))
    top_n = st.slider("Variables en SHAP", min_value=3, max_value=15, value=8)

mod = (metricas_test.get("modelo") or {}).get(grupo) or {}
base = (metricas_test.get("baseline") or {}).get(grupo) or {}
periodo = m.get("periodo_test") or {}

# --- Lectura honesta ---
st.markdown(
    " ".join(
        [
            insignia(f"Producción: {m.get('version_produccion')}", "sube"),
            insignia(f"Métricas válidas: {m.get('version_evaluada')}", "acento"),
            insignia(f"Test {periodo.get('inicio', '—')} → {periodo.get('fin', '—')}"),
            insignia(f"Objetivo: {m.get('target') or '—'}"),
        ]
    ),
    unsafe_allow_html=True,
)
seccion("En pocas palabras")
nota(m.get("conclusion", ""), "aviso", "Lectura honesta del desempeño en test")
nota(m.get("nota", ""), "info", "¿Por qué producción usa otra versión?")

k1, k2, k3, k4 = st.columns(4)
for col, clave, titulo in (
    (k1, "pinball_media", "Pinball media (↓ mejor)"),
    (k2, "pinball_q10", "Pinball P10 · cola baja"),
    (k3, "pinball_q90", "Pinball P90 · cola alta"),
    (k4, "cobertura_p10_p90", "Cobertura P10–P90 (meta 80 %)"),
):
    vm, vb = mod.get(clave), base.get(clave)
    veredicto = mejor_en(clave, vm, vb)
    es_cob = clave == "cobertura_p10_p90"
    with col:
        kpi(
            titulo,
            pct(vm, 1) if es_cob else numero(vm, 4),
            f"{veredicto} · baseline {pct(vb, 1) if es_cob else numero(vb, 4)}",
            veredicto.startswith("▲"),
        )

with st.expander("¿Qué significa cada métrica? (explicación sencilla)", expanded=False):
    st.markdown(
        "- **Baseline:** predecir con los cuantiles históricos del índice (lo que pasó en el "
        "pasado), sin machine learning. Es la vara contra la que se mide el modelo.\n"
        "- **RMSE:** error promedio de la predicción central; menor es mejor.\n"
        "- **R²:** qué tanto explica el modelo la variación; 1 es perfecto, 0 equivale a "
        "predecir el promedio y negativo significa peor que el promedio del periodo.\n"
        "- **Pinball loss:** error propio de los cuantiles (P10, P50, P90): castiga más "
        "quedarse corto en el lado equivocado. Menor es mejor.\n"
        "- **Cobertura P10–P90:** porcentaje de casos reales que cayeron dentro del rango "
        "pesimista-optimista. Lo ideal es 80 %: mucho más significa un rango demasiado ancho "
        "(poco informativo) y mucho menos, uno demasiado optimista."
    )

# --- Métricas de test ---
seccion(f"Test fuera de muestra · {GRUPOS.get(grupo, grupo)} · modelo vs baseline")
t1, t2 = st.columns([1.2, 1])
with t1:
    st.dataframe(
        tabla_formateada(tabla_modelo_vs_baseline(metricas_test, grupo)),
        hide_index=True,
        width="stretch",
    )
    st.caption("▲ Modelo = el modelo es mejor en esa métrica · ▼ Baseline = el baseline es mejor.")
with t2:
    st.plotly_chart(cobertura(mod, base), width="stretch")
st.plotly_chart(
    barras_modelo_baseline(mod, base, PINBALL, "Pinball loss (↓ mejor)"), width="stretch"
)

# --- Validación walk-forward ---
seccion("Validación walk-forward (sin mezclar futuro con pasado)")
v1, v2 = st.columns([1.2, 1])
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
        nota("No hay métricas de validación disponibles.", "aviso")
with v2:
    nota(
        "El modelo se entrenó con datos del pasado y se validó en ventanas posteriores, en "
        "orden cronológico (TimeSeriesSplit con hueco de 1 año entre entrenamiento y "
        "validación), sin barajar los datos. Así se evita usar información del futuro. "
        "Al final se reservaron los últimos 3 años como test, que no se tocaron hasta el "
        f"final. Criterio para elegir variables: {m.get('criterio_eleccion') or '—'}.",
        "info",
        "¿Cómo se validó?",
    )

if conjuntos:
    filas = []
    for nombre in conjuntos:
        c = (m.get("comparacion_conjuntos") or {}).get(nombre) or {}
        vm = (c.get("validacion_modelo") or {}).get("pinball_media")
        vb = (c.get("validacion_baseline") or {}).get("pinball_media")
        tm = (c.get("test_modelo") or {}).get("pinball_media")
        tb = (c.get("test_baseline") or {}).get("pinball_media")
        marca = " ★ elegido" if nombre == m.get("conjunto_elegido") else ""
        filas.append(
            {
                "Conjunto": f"{nombre}{marca}",
                "Variables": c.get("n_variables"),
                "Validación · modelo": numero(vm, 4),
                "Validación · baseline": numero(vb, 4),
                "Validación · mejor": mejor_en("pinball_media", vm, vb),
                "Test · modelo": numero(tm, 4),
                "Test · baseline": numero(tb, 4),
                "Test · mejor": mejor_en("pinball_media", tm, tb),
            }
        )
    st.markdown("**Conjuntos de variables candidatos · pinball media**")
    st.dataframe(pd.DataFrame(filas), hide_index=True, width="stretch")
    st.caption(
        "A: todas las variables · B: sin tasa objetivo (más historia) · C: B sin niveles de "
        "tasas. Se elige en validación, nunca mirando el test."
    )

# --- SHAP ---
seccion("¿Qué variables pesan más? · importancia SHAP global")
s1, s2 = st.columns([1.6, 1])
shap_top = m.get("shap_top") or []
with s1:
    st.plotly_chart(shap_barras(shap_top, top_n), width="stretch")
with s2:
    lineas = [
        f"- **{x['variable']}** · {DESCRIPCION_VARIABLES.get(x['variable'], 'variable técnica')}"
        f" ({x.get('proporcion', 0):.0%})"
        for x in shap_top[:top_n]
        if x.get("proporcion", 0) > 0
    ]
    nota(
        "SHAP mide cuánto mueve cada variable la predicción del modelo, en promedio. "
        "Las condiciones macro (tipo de cambio, tasas e inflación) dominan sobre las "
        "variables de precio del propio índice.",
        "info",
        "Cómo leerlo",
    )
    st.markdown("\n".join(lineas) or "Sin datos de SHAP.")

# --- Corto plazo (1 y 3 meses) ---
corto = m.get("corto") if isinstance(m.get("corto"), dict) else {}
horizontes_corto = corto.get("horizontes") or {}
if horizontes_corto:
    seccion("Corto plazo · 1 y 3 meses · test único")
    st.markdown(
        " ".join(
            [
                insignia(f"Producción: {corto.get('version_produccion') or '—'}", "sube"),
                insignia(f"Métricas válidas: {corto.get('version_evaluada') or '—'}", "acento"),
                insignia("Test evaluado una sola vez, sin recalibrar"),
            ]
        ),
        unsafe_allow_html=True,
    )
    filas_corto = []
    for etiqueta, h in horizontes_corto.items():
        for quien, nombre in (("modelo", "Modelo"), ("baseline", "Baseline")):
            t = ((h.get("test") or {}).get(quien) or {}).get("global") or {}
            v = ((h.get("validacion") or {}).get(quien) or {}).get("global") or {}
            filas_corto.append(
                {
                    "Horizonte": etiqueta,
                    "Alternativa": nombre,
                    "Pinball media (test) ↓": numero(t.get("pinball_media"), 4),
                    "Cobertura P10–P90 (test)": pct(t.get("cobertura_p10_p90"), 1),
                    "Cobertura (validación)": pct(v.get("cobertura_p10_p90"), 1),
                    "RMSE (test)": numero(t.get("rmse_log"), 4),
                    "R² (test)": numero(t.get("r2_log"), 3),
                }
            )
    c1, c2 = st.columns([1.4, 1])
    with c1:
        st.dataframe(pd.DataFrame(filas_corto), hide_index=True, width="stretch")
        st.caption(
            f"Cobertura nominal del intervalo P10–P90: {COBERTURA_NOMINAL:.0%}. Conjunto "
            "elegido en validación: "
            + ", ".join(f"{e} → {h.get('conjunto_elegido')}" for e, h in horizontes_corto.items())
            + "."
        )
    with c2:
        for etiqueta, h in horizontes_corto.items():
            t = h.get("test") or {}
            pm = ((t.get("modelo") or {}).get("global") or {}).get("pinball_media")
            pb = ((t.get("baseline") or {}).get("global") or {}).get("pinball_media")
            veredicto = mejor_en("pinball_media", pm, pb)
            kpi(
                f"Pinball {etiqueta} · test",
                numero(pm, 4),
                f"{veredicto} · baseline {numero(pb, 4)}",
                veredicto.startswith("▲"),
            )
    for h in horizontes_corto.values():
        if h.get("conclusion"):
            nota(h["conclusion"], "aviso", f"Lectura honesta · {h.get('dias')} días hábiles")
    if corto.get("nota_mediana"):
        nota(corto["nota_mediana"], "aviso", "Limitación de la mediana (P50)")
    if corto.get("nota_produccion"):
        nota(corto["nota_produccion"], "info", "¿Qué versión se sirve?")

# --- Acciones individuales ---
if acciones:
    seccion("Acciones individuales · MSFT, NVDA y WALMEX.MX")
    periodo_acc = acciones.get("periodo_test") or {}
    st.markdown(
        " ".join(
            [
                insignia(f"Versión {acciones.get('version') or '—'}", "acento"),
                insignia("Solo largo plazo (12 meses)"),
                insignia(f"Test {periodo_acc.get('inicio', '—')} → {periodo_acc.get('fin', '—')}"),
                insignia("⚠ Sesgo de supervivencia", "aviso"),
            ]
        ),
        unsafe_allow_html=True,
    )
    lectura = lectura_acciones(acciones)
    if lectura:
        nota("\n".join(lectura), "aviso", "Lectura honesta · test único por acción")
    a1, a2 = st.columns([1.3, 1])
    with a1:
        tabla_val_acc = tabla_acciones_validacion(acciones)
        st.markdown("**Validación walk-forward · pinball media por alternativa (↓ mejor)**")
        if tabla_val_acc.empty:
            nota("No hay métricas de validación de acciones.", "aviso")
        else:
            st.dataframe(tabla_val_acc, hide_index=True, width="stretch")
            st.caption(
                "(a) cuantiles históricos propios de cada acción · (b) LightGBM apilado de las "
                "3 acciones · (c) modelo de índices aplicado a la acción, solo como referencia "
                "(vio esos periodos). ★ = alternativa elegida por acción, solo con validación."
            )
    with a2:
        nota(
            "Para cada acción se eligió, solo con la validación walk-forward, entre su "
            "baseline histórico y el modelo apilado. Después se evaluó el test una sola vez, "
            "sin reajustar nada (regla de validación tras usar el test). Por eso se reporta "
            "también cuando la elección resultó peor en test.",
            "info",
            "¿Cómo se eligió?",
        )
    tabla_test_acc = tabla_acciones_test(acciones)
    st.markdown("**Test único (fuera de muestra) · alternativa elegida vs baseline**")
    if tabla_test_acc.empty:
        nota("No hay métricas de test de acciones.", "aviso")
    else:
        st.dataframe(tabla_test_acc, hide_index=True, width="stretch")
        st.caption(
            "▲ Modelo = el modelo tiene menos pinball que el baseline · ▼ Baseline = el "
            "baseline es mejor · ■ Usa el baseline = la acción no usa modelo."
        )
    for texto in notas_texto(acciones.get("notas")):
        nota(texto, "info")

# --- K-Means ---
seccion("Perfiles de riesgo · K-Means" + (" · con acciones" if km_nuevo else ""))
k_opt = km.get("k_optimo_metricas")
k_fijado = k_opt is not None and k_opt != km.get("k_elegido")
if km_nuevo:
    insignias = [
        insignia(f"K-Means vigente: {km.get('version') or 'con acciones'}", "acento"),
        insignia(
            f"k = {km.get('k_elegido') or '—'}"
            + (" · fijado por interpretabilidad" if k_fijado else "")
        ),
    ]
    if k_fijado:
        insignias.append(insignia(f"Óptimo por métricas: k = {k_opt}", "aviso"))
    insignias.append(insignia(f"Anterior (sin acciones): k = {km_previo.get('k_elegido') or '—'}"))
    st.markdown(" ".join(insignias), unsafe_allow_html=True)
    nota(
        str(
            km.get("advertencia")
            or "El k elegido cambió al agregar las acciones: revisa las métricas por k."
        ),
        "info" if k_fijado else "aviso",
        (
            f"¿Por qué k = {km.get('k_elegido')} y no el óptimo por métricas?"
            if k_fijado
            else "Advertencia del agrupamiento"
        ),
    )
dfk = kmeans_df(por_k, *rango_k)
st.plotly_chart(kmeans_metricas(dfk, km.get("k_elegido"), k_opt), width="stretch")
if k_fijado:
    st.caption(
        f"★ = k usado (k = {km.get('k_elegido')}) · ◇ = óptimo por el criterio combinado de "
        f"Silueta y Davies-Bouldin (k = {k_opt})."
    )
q1, q2 = st.columns([1.2, 1])
with q1:
    if not dfk.empty:
        vista = dfk.rename(
            columns={
                "k": "k",
                "inercia": "Inercia (codo)",
                "silueta": "Silueta ↑",
                "davies_bouldin": "Davies-Bouldin ↓",
            }
        )
        vista.insert(
            1,
            "Elegido",
            [
                "★ usado" if k == km.get("k_elegido") else ("◇ óptimo" if k == k_opt else "")
                for k in vista["k"]
            ],
        )
        st.dataframe(vista.round(3), hide_index=True, width="stretch")
with q2:
    nota(
        f"{km.get('justificacion') or ''} Variables: "
        f"{', '.join(km.get('variables') or [])}. Codo: dónde agregar grupos deja de reducir "
        "mucho la inercia. Silueta (más alta = grupos mejor separados) y Davies-Bouldin "
        "(más bajo = grupos más compactos y distintos).",
        "info",
        f"k elegido = {km.get('k_elegido')}",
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
        tabla_a["perfil"] = tabla_a["perfil"].fillna("—")
    for c in ("rendimiento_anual", "volatilidad_anual"):
        if c in tabla_a:
            tabla_a[c] = [pct(v, 1) for v in tabla_a[c]]
    if "sharpe" in tabla_a:
        tabla_a["sharpe"] = [numero(v, 2) for v in tabla_a["sharpe"]]
    st.dataframe(tabla_a, hide_index=True, width="stretch")

if km_nuevo and (km_previo.get("metricas_por_k") or km_previo.get("asignacion")):
    with st.expander(f"K-Means anterior, sin acciones (k = {km_previo.get('k_elegido')})"):
        dfp = kmeans_df(km_previo.get("metricas_por_k") or [], 1, 100)
        if not dfp.empty:
            st.dataframe(dfp.round(3), hide_index=True, width="stretch")
        previos = [
            {"instrumento": a.get("instrumento"), "perfil anterior": a.get("perfil")}
            for a in km_previo.get("asignacion") or []
        ]
        if previos:
            st.dataframe(pd.DataFrame(previos), hide_index=True, width="stretch")
        st.caption(km_previo.get("justificacion") or "")

st.caption(f"Cobertura nominal del intervalo P10–P90: {COBERTURA_NOMINAL:.0%}.")
aviso()
