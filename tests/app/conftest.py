"""Fixtures de la interfaz: API falsa en memoria (sin red) y limpieza de la caché."""

import uuid
from collections.abc import Callable, Iterator
from typing import Any

import pytest
import streamlit as st

from app.components import api

AVISO = "Herramienta educativa. No constituye asesoría financiera."

INSTRUMENTOS = [
    {
        "clave": "^GSPC",
        "nombre": "Índice S&P 500",
        "tipo": "indice",
        "moneda": "USD",
        "indice_referencia": "^GSPC",
        "perfil_riesgo": "moderado",
        "pct_ventanas_agresivo": 0.23,
        "rendimiento_anual": 0.075,
        "volatilidad_anual": 0.183,
        "drawdown_maximo": -0.26,
        "sharpe": 0.12,
        "n_ventanas": 287,
        "activo": True,
    },
    {
        "clave": "SPY",
        "nombre": "ETF que replica el S&P 500",
        "tipo": "etf",
        "moneda": "USD",
        "indice_referencia": "^GSPC",
        "perfil_riesgo": "moderado",
        "pct_ventanas_agresivo": 0.22,
        "rendimiento_anual": 0.094,
        "volatilidad_anual": 0.183,
        "drawdown_maximo": -0.25,
        "sharpe": 0.24,
        "n_ventanas": 287,
        "activo": True,
    },
    {
        "clave": "QQQ",
        "nombre": "ETF que replica el Nasdaq-100",
        "tipo": "etf",
        "moneda": "USD",
        "indice_referencia": "^IXIC",
        "perfil_riesgo": "moderado",
        "pct_ventanas_agresivo": 0.23,
        "rendimiento_anual": 0.123,
        "volatilidad_anual": 0.229,
        "drawdown_maximo": -0.30,
        "sharpe": 0.37,
        "n_ventanas": 287,
        "activo": True,
    },
    {
        "clave": "CETES28",
        "nombre": "CETES a 28 días",
        "tipo": "bancario",
        "moneda": "MXN",
        "indice_referencia": None,
        "perfil_riesgo": "conservador",
        "pct_ventanas_agresivo": 0.0,
        "rendimiento_anual": 0.066,
        "volatilidad_anual": 0.0025,
        "drawdown_maximo": 0.0,
        "sharpe": 0.0,
        "n_ventanas": 299,
        "activo": True,
    },
]

METRICAS_MODELO = {
    "n": 100,
    "rmse_log": 0.135,
    "r2_log": -2.08,
    "pinball_q10": 0.0400,
    "pinball_q50": 0.0561,
    "pinball_q90": 0.0118,
    "pinball_media": 0.0360,
    "cobertura_p10_p90": 0.853,
}
METRICAS_BASELINE = {
    "n": 100,
    "rmse_log": 0.119,
    "r2_log": -1.40,
    "pinball_q10": 0.0409,
    "pinball_q50": 0.0508,
    "pinball_q90": 0.0121,
    "pinball_media": 0.0346,
    "cobertura_p10_p90": 0.899,
}


def metricas() -> dict[str, Any]:
    """Respuesta falsa de /modelo/metricas."""
    test = {
        "modelo": {g: METRICAS_MODELO for g in ("global", "^GSPC", "^IXIC")},
        "baseline": {g: METRICAS_BASELINE for g in ("global", "^GSPC", "^IXIC")},
    }
    return {
        "version_produccion": "v2",
        "version_evaluada": "v1",
        "nota": "La API sirve la versión v2 ... con todos los datos.",
        "conclusion": "El modelo NO supera al baseline en pinball media de test.",
        "target": "target_ret_12m",
        "periodo_test": {"inicio": "2022-11-25", "fin": "2025-11-25"},
        "metricas_test": test,
        "metricas_validacion": {"modelo": METRICAS_MODELO, "baseline": METRICAS_BASELINE},
        "conjunto_elegido": "B",
        "criterio_eleccion": "menor pinball media",
        "comparacion_conjuntos": {
            c: {
                "n_variables": n,
                "validacion_modelo": METRICAS_MODELO,
                "validacion_baseline": METRICAS_BASELINE,
                "test_modelo": METRICAS_MODELO,
                "test_baseline": METRICAS_BASELINE,
            }
            for c, n in (("A", 31), ("B", 29), ("C", 26))
        },
        "kmeans": {
            "k_elegido": 3,
            "justificacion": "k=3 por silueta y DB.",
            "variables": ["rendimiento_anual", "volatilidad_anual"],
            "metricas_por_k": [
                {"k": k, "inercia": 4000 / k, "silueta": 0.5 - 0.01 * k, "davies_bouldin": 0.7}
                for k in range(2, 7)
            ],
            "asignacion": [
                {
                    "instrumento": "SPY",
                    "perfil": "moderado",
                    "rendimiento_anual": 0.094,
                    "volatilidad_anual": 0.183,
                    "sharpe": 0.24,
                    "prop_conservador": 0.07,
                    "prop_moderado": 0.71,
                    "prop_agresivo": 0.22,
                }
            ],
        },
        "shap_top": [
            {"variable": "fix_ret_12m", "mean_abs_shap": 0.0157, "proporcion": 0.40},
            {"variable": "us10y", "mean_abs_shap": 0.0072, "proporcion": 0.19},
        ],
    }


def mercado() -> dict[str, Any]:
    """Respuesta falsa de /mercado/resumen."""
    historia = [
        {
            "fecha": f"{2015 + i // 12}-{i % 12 + 1:02d}-01",
            "inpc": 100 * 1.004**i,
            "inflacion_anual": 0.045,
            "cetes28": 6.0,
        }
        for i in range(120)
    ]
    return {
        "fecha_datos": "2026-11-27",
        "indicadores": {
            "inflacion_anual": 0.0375,
            "inflacion_fecha": "2026-10-01",
            "cetes28": 6.2,
            "cetes28_fecha": "2026-11-26",
            "tasa_real": 0.0236,
            "tasa_objetivo": 6.25,
            "tipo_cambio": 19.66,
            "tipo_cambio_cambio_1d": -0.003,
            "vix": 23.8,
        },
        "cotizaciones": [
            {
                "clave": c,
                "etiqueta": e,
                "ultimo": 100.0,
                "fecha": "2026-11-27",
                "cambio_1d": 0.01,
                "rendimiento_12m": r,
            }
            for c, e, r in (("^GSPC", "S&P500", 0.07), ("^IXIC", "NASDAQ", -0.02))
        ],
        "historia": historia,
        "fuente": "prueba",
        "aviso": AVISO,
    }


def simulacion(monto: float, plazo: float, instrumento: str) -> dict[str, Any]:
    """Simulación falsa con la forma de POST /simulaciones."""
    t = [float(x) for x in range(int(plazo) + 1)]
    es_cetes = instrumento == "CETES28"
    f10, f50, f90 = (1.06, 1.06, 1.06) if es_cetes else (0.95, 1.07, 1.18)
    p10 = [monto * f10**x for x in t]
    p50 = [monto * f50**x for x in t]
    p90 = [monto * f90**x for x in t]
    return {
        "id": str(uuid.uuid4()),
        "usuario_id": None,
        "instrumento": instrumento,
        "indice": None if es_cetes else "^GSPC",
        "monto": monto,
        "plazo_anios": plazo,
        "p10": p10[-1],
        "p50": p50[-1],
        "p90": p90[-1],
        "media": p50[-1],
        "prob_perdida": 0.0 if es_cetes else 0.25,
        "rendimiento_total": {
            "p10": p10[-1] / monto - 1,
            "p50": p50[-1] / monto - 1,
            "p90": p90[-1] / monto - 1,
        },
        "rendimiento_anualizado_p50": f50 - 1,
        "nota_moneda": "Nota de moneda de prueba.",
        "version_modelo": "v2",
        "fecha_condiciones": None if es_cetes else "2026-11-27",
        "n_sims": 1 if es_cetes else 10000,
        "tasa_anual_pct": 6.2 if es_cetes else None,
        "inflacion_anual_supuesta": 0.0375 if es_cetes else None,
        "valor_real_final": p50[-1] / 1.0375**plazo if es_cetes else None,
        "trayectorias": {"t": t, "p10": p10, "p50": p50, "p90": p90, "media": p50, "muestras": []},
        "supuestos": "Supuestos de prueba.",
        "aviso": AVISO,
        "creado_en": "2026-11-28T00:00:00Z",
    }


MESES_HORIZONTE = {"corto_3m": 3, "corto_1m": 1}


def simulacion_corta(monto: float, instrumento: str, horizonte: str) -> dict[str, Any]:
    """Simulación falsa de corto plazo: `t` en años con 4 puntos por mes."""
    meses = MESES_HORIZONTE[horizonte]
    n = 4 * meses
    t = [meses / 12 * k / n for k in range(n + 1)]
    base = simulacion(monto, 1, instrumento)
    es_cetes = instrumento == "CETES28"
    f10, f50, f90 = (1.005, 1.005, 1.005) if es_cetes else (0.94, 1.01, 1.07)
    p10 = [monto * f10 ** (x * 12 / meses) for x in t]
    p50 = [monto * f50 ** (x * 12 / meses) for x in t]
    p90 = [monto * f90 ** (x * 12 / meses) for x in t]
    base.update(
        horizonte=horizonte,
        plazo_meses=meses,
        plazo_anios=meses / 12,
        p10=p10[-1],
        p50=p50[-1],
        p90=p90[-1],
        media=p50[-1],
        prob_perdida=0.0 if es_cetes else 0.42,
        rendimiento_total={
            k: v[-1] / monto - 1 for k, v in (("p10", p10), ("p50", p50), ("p90", p90))
        },
        trayectorias={"t": t, "p10": p10, "p50": p50, "p90": p90, "media": p50, "muestras": []},
        version_modelo="corto-v1",
    )
    if not es_cetes:
        base["cuantiles_horizonte_simple"] = {"q10": -0.06, "q50": 0.01, "q90": 0.07}
        base["cuantiles_base_simple"] = {"q10": -0.05, "q50": 0.01, "q90": 0.06}
    return base


class APIFalsa:
    """Imita las rutas de la API; registra las llamadas recibidas."""

    def __init__(self) -> None:
        self.llamadas: list[tuple[str, str]] = []
        self.simulaciones: dict[str, dict[str, Any]] = {}
        # None = la ruta /simulaciones/horizontes no existe (404), como en la API anterior.
        self.horizontes_disponibles: set[str] | None = None
        self.cuerpos_simulacion: list[dict[str, Any]] = []

    def __call__(self, metodo: str, ruta: str, **kwargs: Any) -> dict[str, Any]:
        """Respuesta según método y ruta."""
        self.llamadas.append((metodo, ruta))
        if ruta == "/salud":
            return {
                "estado": "ok",
                "servicio": "proyectaia-api",
                "modelo_cargado": True,
                "version_modelo": "v2",
                "bd_conectada": True,
            }
        if ruta == "/instrumentos":
            return {"fuente": "bd", "instrumentos": INSTRUMENTOS}
        if ruta == "/mercado/resumen":
            return mercado()
        if ruta == "/modelo/metricas":
            return metricas()
        if ruta == "/simulaciones/horizontes":
            if self.horizontes_disponibles is None:
                raise api.ErrorAPI("Not Found", 404)
            return {
                "horizontes": [
                    {
                        "clave": clave,
                        "etiqueta": clave,
                        "meses": meses,
                        "disponible": clave in self.horizontes_disponibles,
                        "motivo": None
                        if clave in self.horizontes_disponibles
                        else "No se cargaron los modelos de corto plazo.",
                    }
                    for clave, meses in (("largo_12m", 12), ("corto_3m", 3), ("corto_1m", 1))
                ]
            }
        if ruta == "/simulaciones" and metodo == "POST":
            c = kwargs["json"]
            self.cuerpos_simulacion.append(dict(c))
            horizonte = c.get("horizonte", "largo_12m")
            if horizonte == "largo_12m":
                sim = simulacion(c["monto"], c["plazo_anios"], c["instrumento"])
            elif horizonte in (self.horizontes_disponibles or set()):
                sim = simulacion_corta(c["monto"], c["instrumento"], horizonte)
            else:
                raise api.ErrorAPI(f"El horizonte {horizonte} no está disponible.", 503)
            self.simulaciones[sim["id"]] = sim
            return sim
        if ruta.startswith("/simulaciones/"):
            sim_id = ruta.rsplit("/", 1)[-1]
            if sim_id not in self.simulaciones:
                raise api.ErrorAPI(f"No existe la simulación {sim_id}.", 404)
            return self.simulaciones[sim_id]
        if ruta == "/explicacion":
            return {
                "texto": "Si inviertes $10,000 USD… Herramienta educativa.",
                "fuente": getattr(self, "fuente_explicacion", "plantilla"),
                "modelo_llm": getattr(self, "modelo_llm", None),
                "simulacion_id": kwargs["json"]["simulacion_id"],
                "aviso": AVISO,
            }
        raise api.ErrorAPI(f"Ruta no simulada: {metodo} {ruta}", 404)


@pytest.fixture(autouse=True)
def limpiar_cache() -> Iterator[None]:
    """Cada prueba empieza sin caché de Streamlit."""
    st.cache_data.clear()
    yield
    st.cache_data.clear()


@pytest.fixture
def api_falsa(monkeypatch: pytest.MonkeyPatch) -> APIFalsa:
    """Sustituye `api.solicitar` por la API falsa."""
    falsa = APIFalsa()
    monkeypatch.setattr(api, "solicitar", falsa)
    return falsa


@pytest.fixture
def api_caida(monkeypatch: pytest.MonkeyPatch) -> Callable[..., Any]:
    """`api.solicitar` siempre falla como si la API estuviera apagada."""

    def _falla(metodo: str, ruta: str, **kwargs: Any) -> dict[str, Any]:
        raise api.ErrorAPI(api.MENSAJE_SIN_CONEXION)

    monkeypatch.setattr(api, "solicitar", _falla)
    return _falla
