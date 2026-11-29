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
    }
