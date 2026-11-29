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

Uso desde la API (cargar una sola vez al inicio y reutilizar):
    ctx = cargar_contexto(settings)                 # versión de producción
    r = simular(10_000, 3, "SPY", settings=settings, contexto=ctx)
"""

import math
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm

from core.config import Settings, get_settings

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


def nota_moneda(instrumento: str, settings: Settings | None = None) -> str:
    """Texto breve (para no expertos) sobre la moneda y el tipo de rendimiento proyectado."""
    settings = settings or get_settings()
    if instrumento.upper() == settings.cetes_instrument.upper():
        return NOTA_MONEDA_CETES
    return NOTA_MONEDA_MERCADO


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


def cargar_contexto(settings: Settings | None = None, version: str | None = None) -> ContextoMC:
    """Arma el contexto con los modelos de `models/<version>/` y los datos procesados.

    Sin `version` se usa `settings.model_version_produccion` (la versión servida). Pensado
    para llamarse UNA vez al iniciar la API y pasar el resultado a `simular(contexto=...)`.
    """
    from ml.data import cargar_features
    from ml.registry import cargar_artefactos, directorio_version

    settings = settings or get_settings()
    version = version or settings.model_version_produccion
    art = cargar_artefactos(directorio_version(settings, version))
    modelos = {a: art[f"p{round(a * 100)}"] for a in settings.ml_quantiles}
    ruta_macro = Path(settings.data_dir) / "processed" / "macro_disponible.parquet"
    macro = pd.read_parquet(ruta_macro) if ruta_macro.exists() else None
    contexto = construir_contexto(
        modelos,
        art["baseline"],
        art["metadata"]["variables"],
        cargar_features(settings),
        macro,
        settings,
    )
    contexto.version = str(art["metadata"].get("version", version))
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
) -> dict:
    """Escenarios del valor final para `monto` invertido `plazo_anios` en `instrumento`.

    Devuelve P10/P50/P90 del valor final, probabilidad de perder dinero (valor final <
    monto), rendimientos, la serie de trayectorias resumida para graficar, `supuestos`,
    `nota_moneda` (moneda y tipo de rendimiento, en lenguaje sencillo) y `version_modelo`.
    Sin `contexto` carga (y guarda en caché) la versión `settings.model_version_produccion`.
    """
    settings = settings or get_settings()
    if contexto is None:
        contexto = _contexto_cacheado(settings.model_version_produccion)
    n_sims = n_sims or settings.mc_n_sims
    semilla = settings.mc_seed if semilla is None else semilla

    if instrumento.upper() == settings.cetes_instrument.upper():
        if contexto.tasa_cetes is None:
            raise ValueError("No hay tasa de CETES 28 disponible.")
        salida = simular_cetes(monto, plazo_anios, contexto.tasa_cetes, contexto.inflacion_anual)
        salida.update(instrumento=settings.cetes_instrument, indice=None)
        salida["supuestos"] = "Tasa vigente de CETES 28 reinvertida cada 28 días, sin ISR."
        salida["nota_moneda"] = nota_moneda(settings.cetes_instrument, settings)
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
        version_modelo=contexto.version,
    )
    return salida
