"""Armado de /modelo/metricas a partir de la metadata de la versión evaluada y la servida."""

from typing import Any

from core.config import Settings

COBERTURA_NOMINAL = 0.8  # intervalo P10-P90


def _global(metricas_test: dict[str, Any], quien: str) -> dict[str, Any]:
    """Métricas globales de test de `modelo` o `baseline`."""
    return (metricas_test.get(quien) or {}).get("global") or {}


def conclusion(metricas_test: dict[str, Any]) -> str:
    """Lectura honesta, generada con los números, de modelo vs baseline en test."""
    mod, base = _global(metricas_test, "modelo"), _global(metricas_test, "baseline")
    if not mod or not base:
        return "Sin métricas de test disponibles."
    frases = []
    pm, pb = mod.get("pinball_media"), base.get("pinball_media")
    if pm is not None and pb is not None:
        if pm < pb:
            frases.append(
                f"El modelo supera al baseline en pinball media de test ({pm:.4f} vs {pb:.4f})."
            )
        else:
            frases.append(
                f"El modelo NO supera al baseline en pinball media de test ({pm:.4f} vs "
                f"{pb:.4f}); la mediana (P50) es peor que el promedio histórico."
            )
    colas = [
        q
        for q in ("q10", "q90")
        if mod.get(f"pinball_{q}") is not None
        and base.get(f"pinball_{q}") is not None
        and mod[f"pinball_{q}"] < base[f"pinball_{q}"]
    ]
    if colas:
        frases.append(
            "Sí mejora en las colas: pinball de " + " y ".join(c.upper() for c in colas) + "."
        )
    cm, cb = mod.get("cobertura_p10_p90"), base.get("cobertura_p10_p90")
    if cm is not None and cb is not None:
        mas_cerca = abs(cm - COBERTURA_NOMINAL) < abs(cb - COBERTURA_NOMINAL)
        frases.append(
            f"Cobertura del intervalo P10-P90: modelo {cm:.1%} vs baseline {cb:.1%} (nominal "
            f"{COBERTURA_NOMINAL:.0%}); "
            + (
                "el modelo está más cerca de la cobertura nominal con intervalos más angostos."
                if mas_cerca
                else "el baseline está más cerca de la cobertura nominal."
            )
        )
    r2 = mod.get("r2_log")
    if r2 is not None:
        frases.append(
            f"R² en test = {r2:.2f} (negativo): predecir el rendimiento a 12 meses es muy "
            "difícil; por eso se reportan escenarios y no una cifra exacta."
        )
    return " ".join(frases)


def _resumen_conjunto(c: dict[str, Any]) -> dict[str, Any]:
    """Resumen compacto de un conjunto candidato."""
    return {
        "n_variables": c.get("n_variables"),
        "validacion_modelo": c.get("validacion_modelo"),
        "validacion_baseline": c.get("validacion_baseline"),
        "test_modelo": (c.get("test_modelo") or {}).get("global"),
        "test_baseline": (c.get("test_baseline") or {}).get("global"),
    }


def armar_metricas(metadata: dict[str, dict[str, Any]], settings: Settings) -> dict[str, Any]:
    """Respuesta de /modelo/metricas. Lanza KeyError si falta la versión evaluada."""
    v_eval, v_prod = settings.model_version_base_produccion, settings.model_version_produccion
    ev = metadata[v_eval]
    prod = metadata.get(v_prod, {})
    km = ev.get("kmeans") or {}
    metricas_test = ev.get("metricas_test") or {}
    nota = (
        f"La API sirve la versión {v_prod}, entrenada con los mismos hiperparámetros y "
        f"variables que {v_eval} pero con todos los datos disponibles (incluido el periodo de "
        f"test de {v_eval}). Por eso {v_prod} no tiene métricas fuera de muestra propias: las "
        f"métricas válidas son las de {v_eval}."
    )
    if not prod:
        nota += f" (Metadata de {v_prod} no disponible.)"
    return {
        "version_produccion": prod.get("version", v_prod) if prod else v_prod,
        "version_evaluada": ev.get("version", v_eval),
        "nota": nota,
        "conclusion": conclusion(metricas_test),
        "target": ev.get("target"),
        "periodo_test": (ev.get("periodos") or {}).get("test"),
        "metricas_test": metricas_test,
        "metricas_validacion": ev.get("metricas_validacion"),
        "conjunto_elegido": ev.get("conjunto_elegido"),
        "criterio_eleccion": ev.get("criterio_eleccion"),
        "comparacion_conjuntos": {
            k: _resumen_conjunto(v) for k, v in (ev.get("comparacion_conjuntos") or {}).items()
        },
        "kmeans": {
            "k_elegido": km.get("k_elegido"),
            "justificacion": km.get("justificacion"),
            "variables": km.get("variables") or [],
            "metricas_por_k": km.get("metricas_por_k") or [],
            "asignacion": (prod.get("kmeans") or km).get("asignacion") or [],
        },
        "shap_top": ev.get("shap_top") or [],
        "acciones": armar_acciones(metadata, settings),
        "kmeans_acciones": armar_kmeans_acciones(metadata, settings),
    }


def _pinball(m: dict[str, Any] | None) -> float | None:
    """Pinball media de un bloque de métricas (None si falta)."""
    return (m or {}).get("pinball_media")


def resumen_test_acciones(metricas_test: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Por acción: alternativa elegida, pinball de test (modelo y baseline) y si ganó."""
    salida: dict[str, dict[str, Any]] = {}
    for accion, bloque in metricas_test.items():
        elegida = bloque.get("alternativa_elegida")
        pm, pb = _pinball(bloque.get("modelo")), _pinball(bloque.get("baseline"))
        gana: bool | None = None
        if elegida == "modelo" and pm is not None and pb is not None:
            gana = pm < pb
        salida[accion] = {
            "alternativa_elegida": elegida,
            "pinball_modelo": pm,
            "pinball_baseline": pb,
            "elegida_supera_baseline": gana,
            "cambio_vs_baseline": (pm / pb - 1) if gana is not None and pb else None,
        }
    return salida


def conclusion_acciones(resumen: dict[str, dict[str, Any]]) -> str:
    """Lectura honesta, generada con los números, del test único de las acciones."""
    frases = []
    for accion, r in resumen.items():
        pm, pb, cambio = r["pinball_modelo"], r["pinball_baseline"], r["cambio_vs_baseline"]
        if r["alternativa_elegida"] == "baseline":
            frases.append(
                f"{accion}: se usa su baseline histórico propio, porque el modelo no lo superó "
                "en la validación walk-forward."
            )
        elif r["elegida_supera_baseline"]:
            frases.append(
                f"{accion}: el modelo supera a su baseline en test (pinball {pm:.4f} vs "
                f"{pb:.4f}, {cambio:+.0%})."
            )
        elif r["elegida_supera_baseline"] is False:
            frases.append(
                f"{accion}: el modelo, elegido en validación, PIERDE contra su baseline en "
                f"test (pinball {pm:.4f} vs {pb:.4f}, {cambio:+.0%}). Se reporta tal cual y no "
                "se reajusta (ADR-008)."
            )
    return " ".join(frases)


def armar_acciones(
    metadata: dict[str, dict[str, Any]], settings: Settings
) -> dict[str, Any] | None:
    """Sección `acciones` de /modelo/metricas (None si falta la metadata de acciones)."""
    v_eval = settings.model_version_acciones
    v_prod = settings.model_version_acciones_produccion
    ev = metadata.get(v_eval)
    prod = metadata.get(v_prod) or {}
    if not ev:
        reportadas = prod.get("metricas_reportadas") or {}
        if not reportadas:
            return None
        ev = {**prod, **reportadas, "periodos": {"test": reportadas.get("periodo_test")}}
    metricas_test = ev.get("metricas_test") or {}
    resumen = resumen_test_acciones(metricas_test)
    perdieron = [a for a, r in resumen.items() if r["elegida_supera_baseline"] is False]
    nota_perdida = None
    if perdieron:
        nota_perdida = (
            f"{', '.join(perdieron)}: la alternativa elegida por validación perdió contra el "
            "baseline en el test único. La elección fue frágil (diferencia dentro del ruido en "
            "validación) y no se cambia después de ver el test."
        )
    return {
        "version_evaluada": ev.get("version", v_eval),
        "version_produccion": prod.get("version", v_prod) if prod else None,
        "horizonte": ev.get("horizonte", "largo_12m"),
        "target": ev.get("target"),
        "acciones": ev.get("acciones") or list(metricas_test),
        "monedas": ev.get("monedas") or {},
        "criterio_eleccion": ev.get("criterio_eleccion"),
        "alternativas_candidatas": ev.get("alternativas_candidatas") or {},
        "alternativa_por_accion": ev.get("alternativa_por_accion") or {},
        "periodo_test": (ev.get("periodos") or {}).get("test"),
        "metricas_validacion": ev.get("metricas_validacion") or {},
        "metricas_test": metricas_test,
        "resumen_test": resumen,
        "conclusion": conclusion_acciones(resumen),
        "perdieron_en_test": perdieron,
        "nota_perdida_test": nota_perdida,
        "nota_sesgo": ev.get("nota_sesgo"),
        "nota_adr008": ev.get("nota_adr008"),
        "nota_produccion": (
            f"La API sirve {v_prod}, reentrenada con todos los datos y los mismos "
            f"hiperparámetros; sus métricas válidas son las de {v_eval}."
        ),
    }


def armar_kmeans_acciones(
    metadata: dict[str, dict[str, Any]], settings: Settings
) -> dict[str, Any] | None:
    """Sección `kmeans_acciones` (K-Means con acciones) o None si no existe."""
    v_prod = settings.model_version_acciones_produccion
    km = (metadata.get(v_prod) or {}).get("kmeans") or {}
    if not km:
        return None
    por_k = km.get("metricas_por_k") or []
    k = km.get("k_elegido")
    ks = [m["k"] for m in por_k if m.get("k") is not None]
    con_silueta = [m for m in por_k if m.get("silueta") is not None]
    k_silueta = max(con_silueta, key=lambda m: m["silueta"])["k"] if con_silueta else None
    en_borde = bool(ks) and k in (min(ks), max(ks))
    previa = km.get("comparacion_version_previa") or {}
    cambian = [p["instrumento"] for p in previa.get("perfiles") or [] if p.get("cambia")]
    partes = []
    if en_borde:
        partes.append(
            f"k = {k} está en el borde del rango probado ({min(ks)}-{max(ks)}): podría haber "
            "un k mejor fuera del rango."
        )
    if k_silueta is not None and k_silueta != k:
        partes.append(f"La Silueta máxima apunta a k = {k_silueta}.")
    partes.append(
        f"Con este K-Means cambian las etiquetas de los instrumentos existentes respecto a "
        f"{previa.get('version_previa', 'la versión previa')} (k = "
        f"{previa.get('k_previo', '?')}): por ejemplo, los índices y ETFs pasan de "
        "'moderado' a 'moderado-conservador'. Debe revisarse antes de la exposición."
    )
    return {
        "version": v_prod,
        "k_elegido": k,
        "k_silueta_maxima": k_silueta,
        "en_borde_del_rango": en_borde,
        "justificacion": km.get("justificacion"),
        "variables": km.get("variables") or [],
        "n_observaciones": km.get("n_observaciones"),
        "metricas_por_k": por_k,
        "perfiles": km.get("asignacion") or [],
        "comparacion_version_previa": previa,
        "instrumentos_que_cambian_etiqueta": cambian,
        "advertencia": " ".join(partes),
        "nota": km.get("nota"),
    }
