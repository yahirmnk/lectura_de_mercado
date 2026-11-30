"""Fixtures de la interfaz: API falsa en memoria (sin red) y limpieza de la caché."""

import uuid
from collections.abc import Callable, Iterator
from typing import Any

import pytest
import streamlit as st

from app.components import api
from app.i18n import olvidar_ultimo_idioma, t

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

NOTA_SESGO_API = (
    "Acción individual: esta empresa se eligió sabiendo que hoy es exitosa (sesgo de "
    "supervivencia de prueba)."
)


def _accion(
    clave: str, nombre: str, moneda: str, perfil: str, rend: float, vol: float
) -> dict[str, Any]:
    """Instrumento falso de tipo acción con los campos nuevos de /instrumentos."""
    return {
        "clave": clave,
        "nombre": nombre,
        "tipo": "accion",
        "moneda": moneda,
        "indice_referencia": None,
        "perfil_riesgo": perfil,
        "pct_ventanas_agresivo": 0.6 if perfil == "agresivo" else 0.01,
        "rendimiento_anual": rend,
        "volatilidad_anual": vol,
        "drawdown_maximo": -0.4,
        "sharpe": 0.5,
        "n_ventanas": 287,
        "activo": True,
        "disponible": True,
        "horizontes": ["largo_12m"],
        "nota_sesgo": NOTA_SESGO_API,
    }


ACCIONES = [
    _accion(
        "MSFT",
        "Acción individual · software (EE. UU.)",
        "USD",
        "moderado-conservador",
        0.149,
        0.276,
    ),
    _accion(
        "NVDA", "Acción individual · semiconductores (EE. UU.)", "USD", "agresivo", 0.381, 0.524
    ),
    _accion(
        "WALMEX.MX",
        "Acción individual · autoservicio (México)",
        "MXN",
        "moderado-conservador",
        0.12,
        0.25,
    ),
]
MONEDA_ACCION = {a["clave"]: a["moneda"] for a in ACCIONES}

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


def _m(pinball: float, cobertura: float = 0.8) -> dict[str, float]:
    """Métricas falsas mínimas para las acciones."""
    return {
        "pinball_media": pinball,
        "rmse_log": 0.2,
        "r2_log": -0.1,
        "cobertura_p10_p90": cobertura,
    }


def metricas_nuevas() -> dict[str, Any]:
    """/modelo/metricas con las secciones `acciones` y `kmeans_acciones` (API nueva)."""
    m = metricas()
    m["acciones"] = {
        "version": "acciones-v1",
        "alternativa_elegida": {"MSFT": "modelo", "NVDA": "baseline", "WALMEX.MX": "modelo"},
        "metricas_validacion": {
            "MSFT": {
                "baseline": _m(0.0519),
                "modelo": _m(0.0477),
                "referencia_indices": _m(0.0538),
            },
            "NVDA": {"baseline": _m(0.1374), "modelo": _m(0.1543), "referencia_indices": _m(0.179)},
            "WALMEX.MX": {
                "baseline": _m(0.0417),
                "modelo": _m(0.0409),
                "referencia_indices": _m(0.0371),
            },
        },
        "metricas_test": {
            "MSFT": {"alternativa_elegida": "modelo", "baseline": _m(0.0527), "modelo": _m(0.0494)},
            "NVDA": {"alternativa_elegida": "baseline", "baseline": _m(0.1299, 0.691)},
            "WALMEX.MX": {
                "alternativa_elegida": "modelo",
                "baseline": _m(0.0542, 0.611),
                "modelo": _m(0.0627),
            },
        },
        "periodo_test": {"inicio": "2022-11-25", "fin": "2025-11-25"},
        "notas": ["Nota de acciones de prueba."],
    }
    m["kmeans_acciones"] = {
        "version": "acciones-v1-prod",
        "k": 3,
        "k_optimo_metricas": 6,
        "advertencia": "Advertencia K-Means de prueba: k = 3 fijado; el óptimo era k = 6.",
        "metricas_por_k": [
            {"k": k, "inercia": 6000 / k, "silueta": 0.45, "davies_bouldin": 0.7}
            for k in range(2, 7)
        ],
        "perfiles": [
            {
                "instrumento": "NVDA",
                "perfil": "agresivo",
                "rendimiento_anual": 0.381,
                "volatilidad_anual": 0.524,
                "sharpe": 0.74,
                "prop_moderado-conservador": 0.08,
                "prop_moderado": 0.10,
                "prop_moderado-agresivo": 0.18,
                "prop_agresivo": 0.40,
                "prop_muy agresivo": 0.24,
            },
            {
                "instrumento": "SPY",
                "perfil": "moderado-conservador",
                "rendimiento_anual": 0.094,
                "volatilidad_anual": 0.183,
                "sharpe": 0.24,
                "prop_conservador": 0.05,
                "prop_moderado-conservador": 0.65,
                "prop_moderado": 0.30,
            },
        ],
    }
    g = {"pinball_media": 0.0108, "cobertura_p10_p90": 0.746, "rmse_log": 0.044, "r2_log": -0.01}
    m["corto"] = {
        "version_evaluada": "corto-v1",
        "version_produccion": "corto-v1-prod",
        "horizontes": {
            "1m": {
                "dias": 21,
                "conjunto_elegido": "TI",
                "validacion": {"modelo": {"global": g}, "baseline": {"global": g}},
                "test": {
                    "modelo": {"global": g},
                    "baseline": {"global": {**g, "pinball_media": 0.0110}},
                },
                "conclusion": "Conclusión corto de prueba.",
            }
        },
        "nota_mediana": "Nota de mediana de prueba.",
        "nota_produccion": "Nota de producción corto.",
    }
    return m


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


def simulacion_accion(monto: float, plazo: float, instrumento: str) -> dict[str, Any]:
    """Simulación falsa de una acción (campos nuevos: tipo, moneda, nota_sesgo, alternativa)."""
    sim = simulacion(monto, plazo, instrumento)
    sim.update(
        indice=None,
        tipo="accion",
        moneda=MONEDA_ACCION[instrumento],
        nota_sesgo=NOTA_SESGO_API,
        alternativa_anio1="baseline" if instrumento == "NVDA" else "modelo",
        version_modelo="acciones-v1-prod",
    )
    return sim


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


def _serie(
    rend: float, vol: float, sharpe: float | None, caida: float, ops: int, inv: float, acum: float
) -> dict[str, Any]:
    """Métricas falsas de una serie del backtest."""
    return {
        "n_meses": 212,
        "rendimiento_anualizado": rend,
        "volatilidad_anualizada": vol,
        "sharpe": sharpe,
        "caida_maxima": caida,
        "operaciones": ops,
        "operaciones_por_anio": ops / 17.7,
        "pct_meses_invertido": inv,
        "rendimiento_acumulado": acum,
    }


def _curva(inicio: str, fin: str, fuera: set[str]) -> list[dict[str, Any]]:
    """Curva base 100 mensual; la estrategia pasa a CETES en los meses de `fuera` (AAAA-MM)."""
    import pandas as pd

    puntos: list[dict[str, Any]] = []
    e = b = c = 100.0
    for i, f in enumerate(pd.date_range(inicio, fin, freq="ME")):
        if i:
            b *= 1.008
            c *= 1.005
            e *= 1.005 if f.strftime("%Y-%m") in fuera else 1.008
        puntos.append(
            {
                "fecha": f.strftime("%Y-%m-%d"),
                "estrategia": e,
                "comprar_mantener": b,
                "cetes": c,
                "invertido": None if i == 0 else f.strftime("%Y-%m") not in fuera,
            }
        )
    return puntos


def backtest(ticker: str = "^GSPC", moneda: str = "MXN") -> dict[str, Any]:
    """Respuesta falsa de GET /estrategia/backtest con la forma de EXP-008."""
    ajuste = 0.0 if moneda == "MXN" else -0.035
    validacion = {
        "inicio": "2004-12-31",
        "fin": "2022-08-31",
        "n_meses": 212,
        "estrategia": _serie(0.1128 + ajuste, 0.1246, 0.46, -0.285, 3, 0.986, 5.61),
        "comprar_mantener": _serie(0.1054 + ajuste, 0.1268, 0.40, -0.336, 1, 1.0, 4.88),
        "cetes": _serie(0.0589, 0.0056, None, 0.0, 0, 0.0, 1.75),
    }
    igual = _serie(0.1758 + ajuste, 0.1270, 0.53, -0.123, 1, 1.0, 0.61)
    test = {
        "inicio": "2022-11-25",
        "fin": "2025-10-31",
        "n_meses": 35,
        "estrategia": dict(igual),
        "comprar_mantener": dict(igual),
        "cetes": _serie(0.1082, 0.0040, None, 0.0, 0, 0.0, 0.35),
    }
    return {
        "version": "estrategia-v1",
        "ticker": ticker,
        "moneda": moneda,
        "activos": ["^GSPC", "^IXIC"],
        "eleccion": {
            "horizonte": "1m",
            "umbral": -0.13 if ticker == "^GSPC" else -0.135,
            "puntaje_validacion": 0.459,
            "sharpe_validacion": 0.459,
        },
        "metricas": {"validacion": validacion, "test": test},
        "curvas": {
            "validacion": _curva("2004-12-31", "2022-08-31", {"2009-01", "2009-02", "2009-03"}),
            "test": _curva("2022-11-30", "2025-10-31", set()),
        },
        "rejilla_validacion": [
            {"horizonte": h, "umbral": u, "sharpe": s, "operaciones": o, "puntaje": s}
            for h in ("1m", "3m")
            for u, s, o in ((-0.15, 0.40, 1), (-0.13, 0.46, 3), (-0.10, 0.36, 7), (-0.05, 0.16, 29))
        ],
        "supuestos": {"senal": "Invertido en el índice si P10 > umbral.", "costo": "0.1 %."},
        "conclusion": "Conclusión de prueba: en test empata con comprar y mantener.",
        "nota_adr008": "Nota ADR-008 de prueba.",
        "aviso": AVISO,
    }


class APIFalsa:
    """Imita las rutas de la API; registra las llamadas recibidas."""

    def __init__(self) -> None:
        self.llamadas: list[tuple[str, str]] = []
        self.simulaciones: dict[str, dict[str, Any]] = {}
        # None = la ruta /simulaciones/horizontes no existe (404), como en la API anterior.
        self.horizontes_disponibles: set[str] | None = None
        self.cuerpos_simulacion: list[dict[str, Any]] = []
        # True = API anterior: sin acciones ni secciones nuevas en /modelo/metricas.
        self.api_vieja = False
        # Parámetros de cada GET /estrategia/backtest; código HTTP a simular (None = 200).
        self.params_estrategia: list[dict[str, Any]] = []
        self.codigo_estrategia: int | None = None
        self.estrategia_disponible: bool | None = True
        # Cuerpos de cada POST /explicacion (incluye `idioma`).
        self.cuerpos_explicacion: list[dict[str, Any]] = []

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
                "estrategia_disponible": self.estrategia_disponible,
            }
        if ruta == "/instrumentos":
            if self.api_vieja:
                return {"fuente": "bd", "instrumentos": INSTRUMENTOS}
            return {
                "fuente": "bd",
                "instrumentos": INSTRUMENTOS + ACCIONES,
                "version_kmeans": "acciones-v1-prod",
                "k": 6,
            }
        if ruta == "/mercado/resumen":
            return mercado()
        if ruta == "/modelo/metricas":
            return metricas() if self.api_vieja else metricas_nuevas()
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
            if c["instrumento"] in MONEDA_ACCION:
                if horizonte != "largo_12m":
                    raise api.ErrorAPI("Para acciones solo está disponible el largo plazo.", 503)
                sim = simulacion_accion(c["monto"], c["plazo_anios"], c["instrumento"])
            elif horizonte == "largo_12m":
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
        if ruta == "/estrategia/backtest":
            params = dict(kwargs.get("params") or {})
            self.params_estrategia.append(params)
            if self.codigo_estrategia == 503:
                raise api.ErrorAPI("El backtest aún no se ha generado.", 503)
            if self.codigo_estrategia == 422 or params.get("moneda") not in ("MXN", "USD"):
                raise api.ErrorAPI("Ticker fuera del backtest.", 422)
            datos = backtest(params.get("ticker") or "^GSPC", params["moneda"])
            if params.get("idioma") == "en":
                datos["conclusion"] = "Test conclusion: on test it ties with buy-and-hold."
            return datos
        if ruta == "/explicacion":
            cuerpo = dict(kwargs["json"])
            self.cuerpos_explicacion.append(cuerpo)
            en = cuerpo.get("idioma") == "en"
            return {
                "texto": "If you invest $10,000 USD… Educational tool."
                if en
                else "Si inviertes $10,000 USD… Herramienta educativa.",
                "fuente": getattr(self, "fuente_explicacion", "plantilla"),
                "modelo_llm": getattr(self, "modelo_llm", None),
                "simulacion_id": cuerpo["simulacion_id"],
                "idioma": cuerpo.get("idioma", "es"),
                "aviso": "Educational tool. Not financial advice." if en else AVISO,
            }
        raise api.ErrorAPI(f"Ruta no simulada: {metodo} {ruta}", 404)


@pytest.fixture(autouse=True)
def limpiar_cache() -> Iterator[None]:
    """Cada prueba empieza sin caché de Streamlit ni idioma recordado."""
    st.cache_data.clear()
    olvidar_ultimo_idioma()
    yield
    st.cache_data.clear()
    olvidar_ultimo_idioma()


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
        raise api.ErrorAPI(t("api.sin_conexion"))  # como `solicitar`: en el idioma activo

    monkeypatch.setattr(api, "solicitar", _falla)
    return _falla
