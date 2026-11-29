"""Sección `corto` de /modelo/metricas: lectura honesta del test único de 1 y 3 meses."""

from typing import Any

from api.schemas.modelo import CortoOut
from api.services.metricas import armar_corto
from core.config import Settings


def _g(pinball: float, cobertura: float) -> dict[str, Any]:
    """Bloque global mínimo."""
    return {"n": 100, "pinball_media": pinball, "cobertura_p10_p90": cobertura, "r2_log": -0.01}


def _horizonte(pm: float, pb: float, cm: float, cv: float) -> dict[str, Any]:
    """Metadata mínima de un horizonte corto."""
    return {
        "dias": 21,
        "conjunto_elegido": "TI",
        "variables": ["a", "b"],
        "periodos": {"test": {"inicio": "2022-11-25", "fin": "2025-11-25"}},
        "metricas_validacion": {
            "modelo": {"global": _g(0.010, cv)},
            "baseline": {"global": _g(0.011, 0.86)},
        },
        "metricas_test": {
            "modelo": {"global": _g(pm, cm), "^GSPC": _g(pm, cm)},
            "baseline": {"global": _g(pb, 0.86), "^GSPC": _g(pb, 0.86)},
        },
        "shap_top": [{"variable": "us10y", "proporcion": 0.2}],
    }


def _metadata(diferencia_p50: float = 0.0) -> dict[str, dict[str, Any]]:
    return {
        "corto-v1": {
            "version": "corto-v1",
            "criterio_eleccion": "menor pinball en validación",
            "nota_adr008": "Test usado una vez.",
            "horizontes": {
                "1m": _horizonte(0.0108, 0.0110, 0.746, 0.788),
                "3m": _horizonte(0.0189, 0.0186, 0.707, 0.797),
            },
            "condiciones_actuales": {
                "corto_1m": {"p50_ixic_menos_gspc_log": diferencia_p50},
                "corto_3m": {"p50_ixic_menos_gspc_log": diferencia_p50},
            },
        },
        "corto-v1-prod": {"version": "corto-v1-prod"},
    }


def test_corto_reporta_gana_pierde_y_cobertura_baja() -> None:
    d = CortoOut.model_validate(armar_corto(_metadata(), Settings())).model_dump()
    assert d["version_evaluada"] == "corto-v1" and d["version_produccion"] == "corto-v1-prod"
    h1, h3 = d["horizontes"]["1m"], d["horizontes"]["3m"]
    assert "1m: el modelo supera al baseline" in h1["conclusion"]
    assert "3m: el modelo NO supera al baseline" in h3["conclusion"]
    assert "demasiado angosto" in h1["conclusion"] and "74.6%" in h1["conclusion"]
    assert "validación el modelo tuvo 79.7%" in h3["conclusion"]
    assert set(h1["test"]["modelo"]) == {"global", "^GSPC"}
    assert "idéntica" in d["nota_mediana"]
    assert "No se recalibró" in d["nota_produccion"]


def test_corto_sin_nota_mediana_si_difieren_y_none_sin_metadata() -> None:
    d = armar_corto(_metadata(0.01), Settings())
    assert d["nota_mediana"] is None
    assert armar_corto({}, Settings()) is None
