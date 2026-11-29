"""Monte Carlo del monto invertido a partir de los cuantiles estimados.

Supuestos (documentados en vault/03-CRISP-DM/4-Modelado.md):
- El log-rendimiento de un año se modela con una **normal asimétrica por tramos**
  (split-normal): mediana = P50, desviación izquierda = (P50 - P10) / z_0.9 y derecha =
  (P90 - P50) / z_0.9. Así la distribución reproduce exactamente los tres cuantiles.
- Año 1: cuantiles del modelo LightGBM con las condiciones actuales (última fila de
  variables del índice correspondiente; los ETFs usan su índice).
- Años 2 en adelante (`mc_following_years`): "baseline" = cuantiles históricos
  incondicionales del índice (el modelo solo sabe de los próximos 12 meses y las
  condiciones posteriores son desconocidas); "modelo" = repetir los del año 1.
- Los años se muestrean i.i.d. y se componen en log. Un tramo fraccionario f < 1 escala
  la mediana por f y la dispersión por sqrt(f) (incrementos independientes).
- CETES 28: tasa vigente reinvertida cada 28 días (base 360), sin riesgo de mercado; se
  informa además el valor real descontando la inflación anual vigente (opcional).
- Rendimientos de precio en USD: no incluye dividendos, comisiones, impuestos ni tipo de
  cambio. La salida incluye `nota_moneda`, una explicación breve de esto para el usuario.
- Versión servida: `settings.model_version_produccion` (v2 = mismos hiperparámetros y
  variables que v1, reentrenado con todos los datos; sus métricas válidas son las de v1).

Acciones individuales (`settings.yf_acciones`: MSFT, NVDA, WALMEX.MX; solo `largo_12m`):
- Año 1: la alternativa elegida por validación walk-forward para cada acción
  (`ml.train_acciones`): modelo LightGBM apilado de acciones con sus condiciones actuales,
  o el baseline histórico propio de la acción.
- Años 2 en adelante: SIEMPRE el baseline histórico propio de la acción (cuantiles de
  todos sus rendimientos a 12 meses ya realizados), sin importar `mc_following_years`.
- Precio ajustado de yfinance (`auto_adjust`): el ajuste por dividendos y splits hace que
  la serie se comporte como si los dividendos se reinvirtieran. MSFT/NVDA en USD (sin
  tipo de cambio); WALMEX.MX en MXN (BMV). Sin impuestos ni comisiones.
- La salida agrega `nota_sesgo` (sesgo de supervivencia y concentración), `tipo` y
  `moneda`. Para índices, ETFs y CETES `nota_sesgo` es None y el resto no cambia.
- Horizontes cortos de acciones: no hay modelos -> HorizonteNoDisponibleError. Si los
  artefactos de acciones no se cargaron, pedir una acción -> InstrumentoNoDisponibleError.

Horizontes cortos (`horizonte="corto_1m"` o `"corto_3m"`):
- El plazo ES el horizonte (1 o 3 meses); `plazo_anios` se ignora y la salida trae
  `plazo_anios = meses / 12`, `plazo_meses` y `horizonte`.
- Log-rendimiento del horizonte completo ~ split-normal con los P10/P50/P90 del modelo
  corto de producción (`settings.model_version_corto_produccion`) en las condiciones
  actuales; no hay composición de años ni escalado por fracción.
- Trayectorias semanales (4 puntos por mes) con un puente browniano que termina
  exactamente en el valor final simulado (los puntos intermedios son ilustrativos).
- CETES 28: tasa vigente reinvertida cada 28 días durante meses / 12 años.

Uso desde la API (cargar una sola vez al inicio y reutilizar):
    ctx = cargar_contexto(settings)                 # producción: 12 m + cortos si existen
    r = simular(10_000, 3, "SPY", settings=settings, contexto=ctx)
    r = simular(10_000, 1, "SPY", horizonte="corto_3m", settings=settings, contexto=ctx)
    horizontes_disponibles(ctx)                     # ["largo_12m", "corto_3m", "corto_1m"]
    instrumentos_disponibles(ctx, settings)         # catálogo con tipo, moneda y horizontes
    r = simular(10_000, 3, "NVDA", settings=settings, contexto=ctx)   # acción (12 m)
"""

import logging
import math
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm

from core.config import Settings, get_settings

logger = logging.getLogger(__name__)

HORIZONTE_POR_DEFECTO = "largo_12m"
# Horizonte -> meses del plazo (en largo el plazo lo elige el usuario; 12 = meses del modelo).
HORIZONTES: dict[str, int] = {"largo_12m": 12, "corto_3m": 3, "corto_1m": 1}
PUNTOS_POR_MES = 4  # malla semanal aproximada de las trayectorias cortas


class HorizonteNoDisponibleError(ValueError):
    """Se pidió un horizonte corto cuyos modelos no están cargados."""


class InstrumentoNoDisponibleError(ValueError):
    """Se pidió una acción cuyos artefactos (`model_version_acciones_produccion`) no se cargaron."""


def clave_horizonte(etiqueta: str) -> str:
    """Etiqueta de entrenamiento -> clave pública ('3m' -> 'corto_3m')."""
    return f"corto_{etiqueta}"


NOTA_MONEDA_MERCADO = (
    "La proyección usa los cambios de precio del índice en dólares (USD): no incluye "
    "dividendos ni el efecto del tipo de cambio peso-dólar, y el monto se trata como si "
    "se invirtiera directamente en dólares."
)
NOTA_MONEDA_CETES = (
    "La proyección está en pesos mexicanos (MXN) y es nominal: supone que el dinero se "
    "reinvierte cada 28 días a la tasa de CETES vigente hoy, sin descontar inflación ni "
    "impuestos."
)


NOTA_MONEDA_ACCION_USD = (
    "La proyección usa el precio ajustado de la acción en dólares (USD). El ajuste por "
    "dividendos y divisiones (splits) hace que la historia se comporte como si los "
    "dividendos se reinvirtieran en la misma acción (no se reciben en efectivo). No incluye "
    "impuestos, comisiones ni el efecto del tipo de cambio peso-dólar: el monto se trata "
    "como si se invirtiera directamente en dólares."
)
NOTA_MONEDA_ACCION_MXN = (
    "La proyección está en pesos mexicanos (MXN) con el precio ajustado de la acción en la "
    "Bolsa Mexicana de Valores. El ajuste por dividendos y divisiones hace que la historia "
    "se comporte como si los dividendos se reinvirtieran en la misma acción (no se reciben "
    "en efectivo). Es nominal: no descuenta inflación, impuestos ni comisiones."
)
NOTA_SESGO_ACCION = (
    "Acción individual: esta empresa se eligió sabiendo que hoy es exitosa, así que su "
    "historia puede exagerar el rendimiento esperado y ocultar riesgos (sesgo de "
    "supervivencia: las empresas que fracasaron no aparecen). Además, invertir en una sola "
    "empresa concentra el riesgo: puede caer mucho más que un índice y tardar años en "
    "recuperarse, o no hacerlo. Compárala con un índice o con CETES."
)


def ticker_accion(instrumento: str, settings: Settings | None = None) -> str | None:
    """Ticker canónico si `instrumento` es una acción de `settings.yf_acciones`; si no, None."""
    settings = settings or get_settings()
    buscado = instrumento.strip().upper()
    for t in settings.yf_acciones:
        if t.upper() == buscado:
            return t
    return None


def nota_moneda(instrumento: str, settings: Settings | None = None) -> str:
    """Texto breve (para no expertos) sobre la moneda y el tipo de rendimiento proyectado."""
    settings = settings or get_settings()
    if instrumento.upper() == settings.cetes_instrument.upper():
        return NOTA_MONEDA_CETES
    accion = ticker_accion(instrumento, settings)
    if accion is not None:
        if settings.moneda_ticker(accion) == "MXN":
            return NOTA_MONEDA_ACCION_MXN
        return NOTA_MONEDA_ACCION_USD
    return NOTA_MONEDA_MERCADO


def nota_sesgo(instrumento: str, settings: Settings | None = None) -> str | None:
    """Aviso de sesgo de supervivencia y concentración: solo acciones (None en otro caso)."""
    return NOTA_SESGO_ACCION if ticker_accion(instrumento, settings) is not None else None


@dataclass
class ContextoAcciones:
    """Cuantiles (log, 12 m) de las acciones: año 1 (alternativa elegida) y baseline propio."""

    cuantiles_anio1: dict[str, dict[str, float]]
    cuantiles_base: dict[str, dict[str, float]]
    alternativas: dict[str, str]  # ticker -> "modelo" | "baseline"
    fechas_condiciones: dict[str, str] = field(default_factory=dict)
    monedas: dict[str, str] = field(default_factory=dict)
    alpha_bajo: float = 0.1
    alpha_alto: float = 0.9
    version: str | None = None


@dataclass
class ContextoCorto:
    """Cuantiles (log, del horizonte completo) del modelo corto por índice."""

    horizonte: str  # "corto_1m" | "corto_3m"
    dias: int  # 21 | 63
    meses: int  # 1 | 3
    cuantiles_modelo: dict[str, dict[str, float]]
    cuantiles_base: dict[str, dict[str, float]]
    fechas_condiciones: dict[str, str] = field(default_factory=dict)
    alpha_bajo: float = 0.1
    alpha_alto: float = 0.9
    version: str | None = None


@dataclass
class ContextoMC:
    """Insumos del Monte Carlo: cuantiles (log) por índice y tasa de CETES vigente."""

    cuantiles_modelo: dict[str, dict[str, float]]
    cuantiles_base: dict[str, dict[str, float]]
    tasa_cetes: float | None = None  # % anual
    inflacion_anual: float | None = None  # fracción (0.04 = 4 %)
    fechas_condiciones: dict[str, str] = field(default_factory=dict)
    alpha_bajo: float = 0.1
    alpha_alto: float = 0.9
    version: str | None = None  # versión de modelo de la que salen los cuantiles
    # Horizontes cortos cargados ("corto_1m", "corto_3m"); vacío si no hay modelos cortos.
    cortos: dict[str, ContextoCorto] = field(default_factory=dict)
    error_corto: str | None = None  # motivo por el que no se cargaron los cortos
    # Acciones individuales (None si no se cargaron sus artefactos).
    acciones: ContextoAcciones | None = None
    error_acciones: str | None = None  # motivo por el que no se cargaron las acciones


def horizontes_disponibles(contexto: ContextoMC) -> list[str]:
    """Horizontes que se pueden simular con este contexto (largo siempre primero)."""
    return [HORIZONTE_POR_DEFECTO, *[h for h in HORIZONTES if h in contexto.cortos]]


def instrumentos_disponibles(
    contexto: ContextoMC | None, settings: Settings | None = None
) -> list[dict]:
    """Catálogo para la API: instrumento, tipo, moneda, horizontes y si se puede simular.

    Índices y ETFs usan los horizontes del contexto; CETES 28 cualquiera; las acciones
    solo `largo_12m` y únicamente si sus artefactos se cargaron (`disponible`).
    """
    settings = settings or get_settings()
    horizontes = horizontes_disponibles(contexto) if contexto is not None else []
    salida: list[dict] = []
    for t in settings.yf_tickers:
        salida.append(
            {
                "instrumento": t,
                "tipo": settings.tipo_ticker(t),
                "moneda": settings.moneda_ticker(t),
                "indice": settings.ml_etf_index_map.get(t, t),
                "disponible": contexto is not None,
                "horizontes": list(horizontes),
                "alternativa": None,
                "nota_sesgo": None,
            }
        )
    salida.append(
        {
            "instrumento": settings.cetes_instrument,
            "tipo": "cetes",
            "moneda": "MXN",
            "indice": None,
            "disponible": contexto is not None and contexto.tasa_cetes is not None,
            "horizontes": list(HORIZONTES) if contexto is not None else [],
            "alternativa": None,
            "nota_sesgo": None,
        }
    )
    acc = contexto.acciones if contexto is not None else None
    for t in settings.yf_acciones:
        ok = acc is not None and t in acc.cuantiles_anio1
        salida.append(
            {
                "instrumento": t,
                "tipo": settings.tipo_ticker(t),
                "moneda": settings.moneda_ticker(t),
                "indice": None,
                "disponible": ok,
                "horizontes": [HORIZONTE_POR_DEFECTO] if ok else [],
                "alternativa": acc.alternativas.get(t) if ok else None,
                "nota_sesgo": NOTA_SESGO_ACCION,
            }
        )
    return salida


def parametros_split_normal(
    q: dict[str, float], alpha_bajo: float = 0.1, alpha_alto: float = 0.9
) -> tuple[float, float, float]:
    """(mediana, sigma_izq, sigma_der) de una split-normal que pasa por P10/P50/P90."""
    bajo = q[f"q{round(alpha_bajo * 100)}"]
    alto = q[f"q{round(alpha_alto * 100)}"]
    med = q["q50"]
    s_izq = max(med - bajo, 0.0) / -norm.ppf(alpha_bajo)
    s_der = max(alto - med, 0.0) / norm.ppf(alpha_alto)
    return float(med), float(s_izq), float(s_der)


def muestrear_split_normal(
    params: tuple[float, float, float], n: int, rng: np.random.Generator, fraccion: float = 1.0
) -> np.ndarray:
    """Log-rendimientos de un periodo de `fraccion` años (mediana*f, sigma*sqrt(f))."""
    med, s_izq, s_der = params
    z = rng.standard_normal(n)
    sigma = np.where(z < 0, s_izq, s_der)
    return fraccion * med + math.sqrt(fraccion) * sigma * z


def malla_tiempo(plazo_anios: float) -> list[float]:
    """Puntos de tiempo: 0, 1, 2, ..., años completos y el plazo final si es fraccionario."""
    completos = int(math.floor(plazo_anios + 1e-12))
    t = [float(i) for i in range(completos + 1)]
    if plazo_anios - completos > 1e-9:
        t.append(float(plazo_anios))
    return t


def _resumen_trayectorias(valores: np.ndarray, t: list[float], n_muestras: int) -> dict[str, list]:
    """Percentiles por punto de tiempo y algunas trayectorias para graficar."""
    p10, p50, p90 = np.percentile(valores, [10, 50, 90], axis=0)
    return {
        "t": t,
        "p10": p10.tolist(),
        "p50": p50.tolist(),
        "p90": p90.tolist(),
        "media": valores.mean(axis=0).tolist(),
        "muestras": valores[:n_muestras].tolist(),
    }


def simular_desde_cuantiles(
    monto: float,
    plazo_anios: float,
    cuantiles_anio1: dict[str, float],
    cuantiles_siguientes: dict[str, float],
    n_sims: int,
    semilla: int,
    alpha_bajo: float = 0.1,
    alpha_alto: float = 0.9,
    n_muestras: int = 50,
) -> dict:
    """Simula trayectorias del valor con cuantiles de log-rendimiento anual."""
    if monto <= 0 or plazo_anios <= 0:
        raise ValueError("El monto y el plazo deben ser positivos.")
    rng = np.random.default_rng(semilla)
    p1 = parametros_split_normal(cuantiles_anio1, alpha_bajo, alpha_alto)
    p2 = parametros_split_normal(cuantiles_siguientes, alpha_bajo, alpha_alto)
    t = malla_tiempo(plazo_anios)
    log_acum = np.zeros((n_sims, len(t)))
    for i in range(1, len(t)):
        fraccion = t[i] - t[i - 1]
        params = p1 if i == 1 else p2
        log_acum[:, i] = log_acum[:, i - 1] + muestrear_split_normal(params, n_sims, rng, fraccion)
    valores = monto * np.exp(log_acum)
    final = valores[:, -1]
    p10, p50, p90 = np.percentile(final, [10, 50, 90])
    return {
        "monto": float(monto),
        "plazo_anios": float(plazo_anios),
        "n_sims": int(n_sims),
        "semilla": int(semilla),
        "p10": float(p10),
        "p50": float(p50),
        "p90": float(p90),
        "media": float(final.mean()),
        "prob_perdida": float(np.mean(final < monto)),
        "rendimiento_total": {
            "p10": float(p10 / monto - 1),
            "p50": float(p50 / monto - 1),
            "p90": float(p90 / monto - 1),
        },
        "rendimiento_anualizado_p50": float((p50 / monto) ** (1 / plazo_anios) - 1),
        "trayectorias": _resumen_trayectorias(valores, t, n_muestras),
    }


def simular_cetes(
    monto: float, plazo_anios: float, tasa_anual_pct: float, inflacion_anual: float | None = None
) -> dict:
    """CETES 28 a la tasa vigente reinvertida cada 28 días (determinista, sin pérdida nominal)."""
    if monto <= 0 or plazo_anios <= 0:
        raise ValueError("El monto y el plazo deben ser positivos.")
    t = malla_tiempo(plazo_anios)
    factor_28 = 1.0 + tasa_anual_pct / 100.0 * 28.0 / 360.0
    valores = [monto * factor_28 ** (365.0 * ti / 28.0) for ti in t]
    final = valores[-1]
    salida = {
        "monto": float(monto),
        "plazo_anios": float(plazo_anios),
        "n_sims": 1,
        "semilla": None,
        "p10": final,
        "p50": final,
        "p90": final,
        "media": final,
        "prob_perdida": 0.0,
        "rendimiento_total": {k: final / monto - 1 for k in ("p10", "p50", "p90")},
        "rendimiento_anualizado_p50": (final / monto) ** (1 / plazo_anios) - 1,
        "trayectorias": {
            "t": t,
            "p10": valores,
            "p50": valores,
            "p90": valores,
            "media": valores,
            "muestras": [valores],
        },
        "tasa_anual_pct": float(tasa_anual_pct),
    }
    if inflacion_anual is not None:
        real = final / (1.0 + inflacion_anual) ** plazo_anios
        salida["inflacion_anual_supuesta"] = float(inflacion_anual)
        salida["valor_real_final"] = float(real)
        salida["perdida_real_vs_inflacion"] = bool(real < monto)
    return salida


def malla_tiempo_corta(meses: int, puntos_por_mes: int = PUNTOS_POR_MES) -> list[float]:
    """Puntos de tiempo (años) de 0 a meses/12 con `puntos_por_mes` pasos por mes."""
    n = max(int(meses * puntos_por_mes), 1)
    return [meses / 12.0 * k / n for k in range(n + 1)]


def simular_horizonte_corto(
    monto: float,
    meses: int,
    cuantiles_horizonte: dict[str, float],
    n_sims: int,
    semilla: int,
    alpha_bajo: float = 0.1,
    alpha_alto: float = 0.9,
    n_muestras: int = 50,
) -> dict:
    """Simula el valor a `meses` con cuantiles del log-rendimiento de TODO el horizonte.

    El valor final sale de una split-normal que reproduce P10/P50/P90; los puntos
    intermedios se rellenan con un puente browniano (sigma media de los dos lados) que
    termina exactamente en el valor final de cada trayectoria.
    """
    if monto <= 0 or meses <= 0:
        raise ValueError("El monto y el plazo deben ser positivos.")
    rng = np.random.default_rng(semilla)
    params = parametros_split_normal(cuantiles_horizonte, alpha_bajo, alpha_alto)
    t = malla_tiempo_corta(meses)
    plazo = t[-1]
    final_log = muestrear_split_normal(params, n_sims, rng, 1.0)
    sigma_unidad = 0.5 * (params[1] + params[2]) / math.sqrt(plazo)
    log_acum = np.zeros((n_sims, len(t)))
    log_acum[:, -1] = final_log
    for i in range(1, len(t) - 1):
        resto = plazo - t[i - 1]
        paso = t[i] - t[i - 1]
        media = log_acum[:, i - 1] + paso / resto * (final_log - log_acum[:, i - 1])
        desv = sigma_unidad * math.sqrt(paso * (plazo - t[i]) / resto)
        log_acum[:, i] = media + desv * rng.standard_normal(n_sims)
    valores = monto * np.exp(log_acum)
    final = valores[:, -1]
    p10, p50, p90 = np.percentile(final, [10, 50, 90])
    return {
        "monto": float(monto),
        "plazo_anios": float(plazo),
        "n_sims": int(n_sims),
        "semilla": int(semilla),
        "p10": float(p10),
        "p50": float(p50),
        "p90": float(p90),
        "media": float(final.mean()),
        "prob_perdida": float(np.mean(final < monto)),
        "rendimiento_total": {
            "p10": float(p10 / monto - 1),
            "p50": float(p50 / monto - 1),
            "p90": float(p90 / monto - 1),
        },
        "rendimiento_anualizado_p50": float((p50 / monto) ** (1 / plazo) - 1),
        "trayectorias": _resumen_trayectorias(valores, t, n_muestras),
    }


def construir_contexto(
    modelos: dict,
    baseline,
    columnas: list[str],
    df: pd.DataFrame,
    macro: pd.DataFrame | None,
    settings: Settings,
) -> ContextoMC:
    """Contexto con modelos en memoria: cuantiles para la última fila de cada índice."""
    from ml.data import ultima_fila_features
    from ml.quantile import predecir_ordenado

    alphas = sorted(modelos)
    q_modelo, q_base, fechas = {}, {}, {}
    for indice in settings.ml_train_tickers:
        fecha, fila = ultima_fila_features(df, indice, columnas)
        pred = predecir_ordenado(modelos, fila).iloc[0]
        q_modelo[indice] = {k: float(v) for k, v in pred.items()}
        q_base[indice] = baseline.cuantiles_actuales(indice)
        fechas[indice] = fecha.date().isoformat()
    tasa = infl = None
    if macro is not None and "cetes28" in macro:
        tasa = float(macro["cetes28"].dropna().iloc[-1])
    if macro is not None and "inflacion_anual" in macro:
        infl = float(macro["inflacion_anual"].dropna().iloc[-1])
    return ContextoMC(q_modelo, q_base, tasa, infl, fechas, alphas[0], alphas[-1])


def construir_contextos_cortos(
    modelos: dict[str, dict],
    baselines: dict[str, object],
    variables: dict[str, list[str]],
    dias: dict[str, int],
    df: pd.DataFrame,
    settings: Settings,
    version: str | None = None,
) -> dict[str, ContextoCorto]:
    """Contextos cortos (clave 'corto_1m'/'corto_3m') con la última fila de cada índice.

    `modelos`, `baselines`, `variables` y `dias` van indexados por etiqueta ('1m', '3m').
    """
    from ml.data import ultima_fila_features
    from ml.quantile import predecir_ordenado

    salida: dict[str, ContextoCorto] = {}
    for etq, mods in modelos.items():
        clave = clave_horizonte(etq)
        if clave not in HORIZONTES:
            continue
        alphas = sorted(mods)
        q_modelo, q_base, fechas = {}, {}, {}
        for indice in settings.ml_train_tickers:
            fecha, fila = ultima_fila_features(df, indice, variables[etq])
            pred = predecir_ordenado(mods, fila).iloc[0]
            q_modelo[indice] = {k: float(v) for k, v in pred.items()}
            q_base[indice] = baselines[etq].cuantiles_actuales(indice)
            fechas[indice] = fecha.date().isoformat()
        salida[clave] = ContextoCorto(
            horizonte=clave,
            dias=int(dias[etq]),
            meses=HORIZONTES[clave],
            cuantiles_modelo=q_modelo,
            cuantiles_base=q_base,
            fechas_condiciones=fechas,
            alpha_bajo=alphas[0],
            alpha_alto=alphas[-1],
            version=version,
        )
    return salida


def cargar_contextos_cortos(
    settings: Settings, df: pd.DataFrame, version: str | None = None
) -> dict[str, ContextoCorto]:
    """Carga `models/<version>/` corto (h1m_p10.joblib..., baseline_h1m.joblib, metadata).

    Sin `version` usa `settings.model_version_corto_produccion`. Lanza FileNotFoundError
    si la versión no existe.
    """
    from ml.registry import cargar_artefactos, directorio_version

    version = version or settings.model_version_corto_produccion
    art = cargar_artefactos(directorio_version(settings, version))
    meta = art["metadata"]
    modelos, baselines, variables, dias = {}, {}, {}, {}
    for etq, info in meta["horizontes"].items():
        modelos[etq] = {a: art[f"h{etq}_p{round(a * 100)}"] for a in settings.ml_quantiles}
        baselines[etq] = art[f"baseline_h{etq}"]
        variables[etq] = list(info["variables"])
        dias[etq] = int(info["dias"])
    return construir_contextos_cortos(
        modelos, baselines, variables, dias, df, settings, str(meta.get("version", version))
    )


def cargar_contexto(
    settings: Settings | None = None,
    version: str | None = None,
    *,
    version_corto: str | None = None,
    incluir_corto: bool = True,
    version_acciones: str | None = None,
    incluir_acciones: bool = True,
) -> ContextoMC:
    """Arma el contexto con los modelos de `models/<version>/` y los datos procesados.

    Sin `version` se usa `settings.model_version_produccion` (la versión servida). Pensado
    para llamarse UNA vez al iniciar la API y pasar el resultado a `simular(contexto=...)`.
    Con `incluir_corto` también carga los modelos cortos (`version_corto` o
    `settings.model_version_corto_produccion`); si no existen o fallan, el largo sigue
    funcionando, `contexto.cortos` queda vacío y `contexto.error_corto` explica el motivo.
    Con `incluir_acciones` carga también las acciones (`version_acciones` o
    `settings.model_version_acciones_produccion`) una sola vez; si faltan, índices, ETFs y
    CETES funcionan igual y `contexto.error_acciones` explica el motivo.
    """
    from ml.data import cargar_features
    from ml.registry import cargar_artefactos, directorio_version

    settings = settings or get_settings()
    version = version or settings.model_version_produccion
    art = cargar_artefactos(directorio_version(settings, version))
    modelos = {a: art[f"p{round(a * 100)}"] for a in settings.ml_quantiles}
    ruta_macro = Path(settings.data_dir) / "processed" / "macro_disponible.parquet"
    macro = pd.read_parquet(ruta_macro) if ruta_macro.exists() else None
    df = cargar_features(settings)
    contexto = construir_contexto(
        modelos,
        art["baseline"],
        art["metadata"]["variables"],
        df,
        macro,
        settings,
    )
    contexto.version = str(art["metadata"].get("version", version))
    if incluir_corto:
        try:
            contexto.cortos = cargar_contextos_cortos(settings, df, version_corto)
        except (FileNotFoundError, KeyError, ValueError) as exc:
            contexto.error_corto = f"{type(exc).__name__}: {exc}"
            logger.warning("Modelos de corto plazo no disponibles: %s", contexto.error_corto)
    if incluir_acciones:
        from ml.acciones import cargar_contexto_acciones

        try:
            contexto.acciones = cargar_contexto_acciones(settings, df, version_acciones)
        except (FileNotFoundError, KeyError, ValueError) as exc:
            contexto.error_acciones = f"{type(exc).__name__}: {exc}"
            logger.warning("Modelos de acciones no disponibles: %s", contexto.error_acciones)
    return contexto


@lru_cache(maxsize=4)
def _contexto_cacheado(version: str) -> ContextoMC:
    """Contexto en caché por versión de modelo (para la API)."""
    return cargar_contexto(get_settings(), version)


def simular(
    monto: float,
    plazo_anios: int | float,
    instrumento: str,
    *,
    n_sims: int | None = None,
    semilla: int | None = None,
    settings: Settings | None = None,
    contexto: ContextoMC | None = None,
    horizonte: str = HORIZONTE_POR_DEFECTO,
) -> dict:
    """Escenarios del valor final para `monto` invertido `plazo_anios` en `instrumento`.

    Devuelve P10/P50/P90 del valor final, probabilidad de perder dinero (valor final <
    monto), rendimientos, la serie de trayectorias resumida para graficar, `supuestos`,
    `nota_moneda` (moneda y tipo de rendimiento, en lenguaje sencillo) y `version_modelo`.
    Sin `contexto` carga (y guarda en caché) la versión `settings.model_version_produccion`.

    `nota_sesgo` es None salvo en acciones (MSFT, NVDA, WALMEX.MX), que además traen `tipo`,
    `moneda` y `alternativa_anio1` y solo admiten "largo_12m".

    `horizonte`: "largo_12m" (por defecto; exactamente el comportamiento original, sin
    más campo nuevo que `nota_sesgo`), "corto_3m" o "corto_1m" (el plazo es el horizonte y
    `plazo_anios` se ignora; la salida agrega `horizonte` y `plazo_meses`). Un horizonte
    desconocido lanza ValueError; uno corto sin modelos cargados,
    HorizonteNoDisponibleError (subclase).
    """
    if horizonte not in HORIZONTES:
        raise ValueError(f"Horizonte desconocido: {horizonte}. Opciones: {', '.join(HORIZONTES)}.")
    settings = settings or get_settings()
    if contexto is None:
        contexto = _contexto_cacheado(settings.model_version_produccion)
    n_sims = n_sims or settings.mc_n_sims
    semilla = settings.mc_seed if semilla is None else semilla
    accion = ticker_accion(instrumento, settings)
    if accion is not None:
        return _simular_accion(
            monto, plazo_anios, accion, horizonte, n_sims, semilla, settings, contexto
        )
    if horizonte != HORIZONTE_POR_DEFECTO:
        return _simular_corto(monto, instrumento, horizonte, n_sims, semilla, settings, contexto)

    if instrumento.upper() == settings.cetes_instrument.upper():
        if contexto.tasa_cetes is None:
            raise ValueError("No hay tasa de CETES 28 disponible.")
        salida = simular_cetes(monto, plazo_anios, contexto.tasa_cetes, contexto.inflacion_anual)
        salida.update(instrumento=settings.cetes_instrument, indice=None)
        salida["supuestos"] = "Tasa vigente de CETES 28 reinvertida cada 28 días, sin ISR."
        salida["nota_moneda"] = nota_moneda(settings.cetes_instrument, settings)
        salida["nota_sesgo"] = None
        salida["version_modelo"] = contexto.version
        return salida

    from ml.data import indice_de_instrumento

    indice = indice_de_instrumento(instrumento, settings)
    q1 = contexto.cuantiles_modelo[indice]
    if settings.mc_following_years == "modelo":
        q_sig = q1
    else:
        q_sig = contexto.cuantiles_base[indice]
    salida = simular_desde_cuantiles(
        monto,
        float(plazo_anios),
        q1,
        q_sig,
        n_sims,
        semilla,
        contexto.alpha_bajo,
        contexto.alpha_alto,
        settings.mc_n_paths_plot,
    )
    salida.update(
        instrumento=instrumento,
        indice=indice,
        fecha_condiciones=contexto.fechas_condiciones.get(indice),
        cuantiles_anio1_simple={k: math.expm1(v) for k, v in q1.items()},
        cuantiles_siguientes_simple={k: math.expm1(v) for k, v in q_sig.items()},
        supuestos=(
            "Año 1: cuantiles del modelo con las condiciones actuales del índice; años "
            f"siguientes: {settings.mc_following_years} (cuantiles históricos). "
            "Split-normal en log-rendimiento, años i.i.d.; rendimiento de precio en USD sin "
            "dividendos ni comisiones. Por qué el escenario central sube más el primer año: "
            "(1) el año 1 usa la predicción del modelo para las condiciones actuales, que hoy "
            "es algo más optimista que el histórico; y (2) sobre todo, los rendimientos "
            "anuales tienen caídas fuertes ocasionales (asimetría negativa): un solo año "
            "típico sube alrededor de 9-11 %, pero al encadenar varios años el escenario "
            "central se acerca al crecimiento promedio compuesto, de alrededor de 6-7 % anual, "
            "porque tarde o temprano alguno de esos años trae una caída."
        ),
        nota_moneda=nota_moneda(instrumento, settings),
        nota_sesgo=None,
        version_modelo=contexto.version,
    )
    return salida


def _simular_corto(
    monto: float,
    instrumento: str,
    horizonte: str,
    n_sims: int,
    semilla: int,
    settings: Settings,
    contexto: ContextoMC,
) -> dict:
    """Simulación de un horizonte corto (1 o 3 meses); ver `simular`."""
    meses = HORIZONTES[horizonte]
    plazo = meses / 12.0
    corto = contexto.cortos.get(horizonte)
    extra = {"horizonte": horizonte, "plazo_meses": meses}
    unidad = "mes" if meses == 1 else "meses"

    if instrumento.upper() == settings.cetes_instrument.upper():
        if contexto.tasa_cetes is None:
            raise ValueError("No hay tasa de CETES 28 disponible.")
        salida = simular_cetes(monto, plazo, contexto.tasa_cetes, contexto.inflacion_anual)
        salida.update(instrumento=settings.cetes_instrument, indice=None, **extra)
        salida["supuestos"] = (
            f"Tasa vigente de CETES 28 reinvertida cada 28 días durante {meses} {unidad}, sin ISR."
        )
        salida["nota_moneda"] = nota_moneda(settings.cetes_instrument, settings)
        salida["nota_sesgo"] = None
        salida["version_modelo"] = corto.version if corto else None
        return salida

    if corto is None:
        motivo = f" ({contexto.error_corto})" if contexto.error_corto else ""
        raise HorizonteNoDisponibleError(
            f"El horizonte {horizonte} no está disponible: no se cargaron los modelos de "
            f"corto plazo{motivo}."
        )
    from ml.data import indice_de_instrumento

    indice = indice_de_instrumento(instrumento, settings)
    q = corto.cuantiles_modelo[indice]
    q_base = corto.cuantiles_base[indice]
    salida = simular_horizonte_corto(
        monto,
        meses,
        q,
        n_sims,
        semilla,
        corto.alpha_bajo,
        corto.alpha_alto,
        settings.mc_n_paths_plot,
    )
    salida.update(
        instrumento=instrumento,
        indice=indice,
        fecha_condiciones=corto.fechas_condiciones.get(indice),
        cuantiles_horizonte_simple={k: math.expm1(v) for k, v in q.items()},
        cuantiles_base_simple={k: math.expm1(v) for k, v in q_base.items()},
        supuestos=(
            f"Horizonte de {meses} {unidad}: P10/P50/P90 del modelo de corto plazo "
            f"({corto.version}) con las condiciones actuales del índice ({indice}), sin "
            "composición de años. Split-normal en log-rendimiento del horizonte completo; "
            "los puntos intermedios de las trayectorias son un puente browniano ilustrativo. "
            "Rendimiento de precio en USD sin dividendos ni comisiones. A plazos tan cortos "
            "domina el ruido del mercado: el rango P10-P90 importa más que la mediana."
        ),
        nota_moneda=nota_moneda(instrumento, settings),
        nota_sesgo=None,
        version_modelo=corto.version,
        **extra,
    )
    return salida


def _simular_accion(
    monto: float,
    plazo_anios: int | float,
    accion: str,
    horizonte: str,
    n_sims: int,
    semilla: int,
    settings: Settings,
    contexto: ContextoMC,
) -> dict:
    """Simulación de una acción individual (solo 12 m); ver `simular`."""
    if horizonte != HORIZONTE_POR_DEFECTO:
        raise HorizonteNoDisponibleError(
            f"El horizonte {horizonte} no está disponible para {accion}: las acciones "
            f"individuales solo tienen el horizonte {HORIZONTE_POR_DEFECTO}."
        )
    acc = contexto.acciones
    if acc is None or accion not in acc.cuantiles_anio1:
        motivo = f" ({contexto.error_acciones})" if contexto.error_acciones else ""
        raise InstrumentoNoDisponibleError(
            f"La acción {accion} no está disponible: no se cargaron los modelos de "
            f"acciones{motivo}."
        )
    q1 = acc.cuantiles_anio1[accion]
    q_sig = acc.cuantiles_base[accion]
    alternativa = acc.alternativas.get(accion, "baseline")
    moneda = acc.monedas.get(accion, settings.moneda_ticker(accion))
    salida = simular_desde_cuantiles(
        monto,
        float(plazo_anios),
        q1,
        q_sig,
        n_sims,
        semilla,
        acc.alpha_bajo,
        acc.alpha_alto,
        settings.mc_n_paths_plot,
    )
    if alternativa == "modelo":
        texto_anio1 = (
            "Año 1: cuantiles del modelo LightGBM de acciones (apilado de MSFT, NVDA y "
            "WALMEX.MX) con las condiciones actuales de la acción"
        )
    else:
        texto_anio1 = (
            "Año 1: cuantiles históricos propios de la acción (el modelo de acciones no "
            "superó a este baseline en la validación walk-forward)"
        )
    salida.update(
        instrumento=accion,
        indice=None,
        tipo=settings.tipo_ticker(accion),
        moneda=moneda,
        alternativa_anio1=alternativa,
        fecha_condiciones=acc.fechas_condiciones.get(accion),
        cuantiles_anio1_simple={k: math.expm1(v) for k, v in q1.items()},
        cuantiles_siguientes_simple={k: math.expm1(v) for k, v in q_sig.items()},
        supuestos=(
            f"{texto_anio1}; años siguientes: cuantiles históricos propios de la acción "
            "(todos sus rendimientos a 12 meses ya realizados). Split-normal en "
            "log-rendimiento, años i.i.d.; precio ajustado por dividendos y splits, en "
            f"{moneda}, sin impuestos ni comisiones. Una sola empresa: la historia de una "
            "acción exitosa no garantiza su futuro."
        ),
        nota_moneda=nota_moneda(accion, settings),
        nota_sesgo=nota_sesgo(accion, settings),
        version_modelo=acc.version,
    )
    return salida
