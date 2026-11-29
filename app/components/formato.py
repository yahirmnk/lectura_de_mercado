"""Funciones puras de formato y transformación (sin Streamlit, fáciles de probar)."""

import math
from typing import Any

import pandas as pd

COBERTURA_NOMINAL = 0.8

PERFILES = ("conservador", "moderado", "agresivo")

# Etiquetas genéricas (sin marcas de terceros) para la interfaz.
ETIQUETAS_TICKER = {"^GSPC": "S&P500", "^IXIC": "NASDAQ", "^VIX": "VIX"}

NOMBRES_METRICAS = {
    "rmse_log": "RMSE (log)",
    "r2_log": "R² (log)",
    "pinball_q10": "Pinball P10",
    "pinball_q50": "Pinball P50",
    "pinball_q90": "Pinball P90",
    "pinball_media": "Pinball media",
    "cobertura_p10_p90": "Cobertura P10–P90",
    "ancho_medio_log": "Ancho medio P10–P90 (log)",
}

# Dirección "mejor": -1 = menor es mejor, +1 = mayor es mejor, 0 = más cerca del 80 %.
DIRECCION_METRICAS = {
    "rmse_log": -1,
    "r2_log": 1,
    "pinball_q10": -1,
    "pinball_q50": -1,
    "pinball_q90": -1,
    "pinball_media": -1,
    "cobertura_p10_p90": 0,
    "ancho_medio_log": -1,
}


def es_numero(x: Any) -> bool:
    """True si x es un número finito."""
    return isinstance(x, int | float) and not isinstance(x, bool) and math.isfinite(x)


def flecha(x: float | None, umbral: float = 0.0) -> str:
    """▲ si x > umbral, ▼ si x < umbral, ■ si es igual o no hay dato."""
    if not es_numero(x):
        return "■"
    if x > umbral:
        return "▲"
    if x < umbral:
        return "▼"
    return "■"


def dinero(valor: float | None, moneda: str = "MXN", decimales: int = 0) -> str:
    """'$12,345 MXN'. Sin dato → '—'."""
    if not es_numero(valor):
        return "—"
    signo = "-" if valor < 0 else ""
    return f"{signo}${abs(valor):,.{decimales}f} {moneda}".strip()


def pct(x: float | None, decimales: int = 1, signo: bool = False) -> str:
    """Fracción → porcentaje ('0.034' → '3.4%'). Con `signo`, '+3.4%'."""
    if not es_numero(x):
        return "—"
    return f"{x * 100:+.{decimales}f}%" if signo else f"{x * 100:.{decimales}f}%"


def pct_flecha(x: float | None, decimales: int = 1) -> str:
    """'▲ +3.4%' / '▼ -2.0%' (no depende solo del color)."""
    return f"{flecha(x)} {pct(x, decimales, signo=True)}"


def numero(x: float | None, decimales: int = 2) -> str:
    """Número con separador de miles."""
    return f"{x:,.{decimales}f}" if es_numero(x) else "—"


def plazo_texto(anios: float) -> str:
    """'1 año', '2.5 años'."""
    valor = f"{anios:g}"
    return f"{valor} año" if anios == 1 else f"{valor} años"


def meses_texto(meses: int | float) -> str:
    """'1 mes', '3 meses'."""
    valor = f"{meses:g}"
    return f"{valor} mes" if meses == 1 else f"{valor} meses"


def es_corto(sim: dict[str, Any]) -> bool:
    """True si la simulación es de un horizonte corto (1 o 3 meses)."""
    return str(sim.get("horizonte") or "largo_12m").startswith("corto")


def plazo_simulacion(sim: dict[str, Any]) -> str:
    """Plazo legible de una simulación: '3 meses' en corto plazo, '5 años' en largo."""
    if es_corto(sim):
        meses = sim.get("plazo_meses")
        if not es_numero(meses):
            meses = round(float(sim.get("plazo_anios") or 0) * 12)
        return meses_texto(meses)
    return plazo_texto(float(sim.get("plazo_anios") or 0))


def eje_tiempo(sim: dict[str, Any]) -> tuple[float, str]:
    """Factor para convertir `trayectorias.t` (años) y título del eje X del abanico.

    Largo plazo → años; 3 meses → meses; 1 mes → semanas.
    """
    if not es_corto(sim):
        return 1.0, "Años"
    meses = sim.get("plazo_meses")
    if not es_numero(meses):
        meses = round(float(sim.get("plazo_anios") or 0) * 12)
    if meses <= 1:
        return 52.0, "Semanas"
    return 12.0, "Meses"


def valor_inflacion(
    monto: float, inflacion_anual: float | None, plazo_anios: float
) -> float | None:
    """Monto necesario al final del plazo para conservar el poder adquisitivo."""
    if not es_numero(inflacion_anual):
        return None
    return float(monto * (1 + inflacion_anual) ** plazo_anios)


def curva_inflacion(
    monto: float, inflacion_anual: float | None, tiempos: list[float]
) -> list[float] | None:
    """Valor que iguala a la inflación en cada tiempo t (años)."""
    if not es_numero(inflacion_anual):
        return None
    return [float(monto * (1 + inflacion_anual) ** t) for t in tiempos]


def rendimiento_real(
    rend_total: float, inflacion_anual: float | None, plazo: float
) -> float | None:
    """Rendimiento total descontando la inflación acumulada del plazo."""
    if not es_numero(inflacion_anual) or not es_numero(rend_total):
        return None
    return float((1 + rend_total) / (1 + inflacion_anual) ** plazo - 1)


def trayectorias_df(sim: dict[str, Any]) -> pd.DataFrame:
    """DataFrame (t, p10, p50, p90, media) de las trayectorias de una simulación."""
    tr = sim.get("trayectorias") or {}
    columnas = ("t", "p10", "p50", "p90", "media")
    return pd.DataFrame({c: tr.get(c, []) for c in columnas})


def etiqueta_instrumento(inst: dict[str, Any]) -> str:
    """'SPY · ETF que replica el S&P 500 (USD)'."""
    return f"{inst['clave']} · {inst.get('nombre', '')} ({inst.get('moneda', '')})"


def simbolo_ticker(clave: str) -> str:
    """Etiqueta corta para el ticker."""
    return ETIQUETAS_TICKER.get(clave, clave)


def filtrar_instrumentos(
    catalogo: list[dict[str, Any]],
    perfiles: list[str] | None = None,
    tipos: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Filtra el catálogo por perfil de riesgo y tipo (listas vacías/None = sin filtro)."""
    salida = []
    for inst in catalogo:
        if perfiles and inst.get("perfil_riesgo") not in perfiles:
            continue
        if tipos and inst.get("tipo") not in tipos:
            continue
        salida.append(inst)
    return salida


def resumen_simulaciones(simulaciones: list[dict[str, Any]]) -> pd.DataFrame:
    """Tabla lado a lado de varias simulaciones (para el Comparador)."""
    filas = []
    for s in simulaciones:
        rt = s.get("rendimiento_total") or {}
        filas.append(
            {
                "Instrumento": s.get("instrumento"),
                "Moneda": "MXN" if s.get("tasa_anual_pct") is not None else "USD",
                "P10": s.get("p10"),
                "P50": s.get("p50"),
                "P90": s.get("p90"),
                "Rend. P10": rt.get("p10"),
                "Rend. P50": rt.get("p50"),
                "Rend. P90": rt.get("p90"),
                "Anual P50": s.get("rendimiento_anualizado_p50"),
                "Prob. pérdida": s.get("prob_perdida"),
            }
        )
    return pd.DataFrame(filas)


def mejor_en(clave: str, valor_modelo: float | None, valor_baseline: float | None) -> str:
    """'▲ Modelo', '▼ Baseline' o '■ Empate' según la dirección de la métrica."""
    if not es_numero(valor_modelo) or not es_numero(valor_baseline):
        return "—"
    direccion = DIRECCION_METRICAS.get(clave, -1)
    if direccion == 0:
        dm = abs(valor_modelo - COBERTURA_NOMINAL)
        db = abs(valor_baseline - COBERTURA_NOMINAL)
    else:
        dm, db = -direccion * valor_modelo, -direccion * valor_baseline
    if math.isclose(dm, db, rel_tol=1e-9, abs_tol=1e-12):
        return "■ Empate"
    return "▲ Modelo" if dm < db else "▼ Baseline"


def tabla_modelo_vs_baseline(
    metricas_test: dict[str, dict[str, Any]], grupo: str = "global"
) -> pd.DataFrame:
    """Tabla de métricas de test (modelo vs baseline) con la columna 'Mejor'."""
    mod = (metricas_test.get("modelo") or {}).get(grupo) or {}
    base = (metricas_test.get("baseline") or {}).get(grupo) or {}
    filas = []
    for clave, nombre in NOMBRES_METRICAS.items():
        if clave not in mod and clave not in base:
            continue
        vm, vb = mod.get(clave), base.get(clave)
        filas.append(
            {
                "Métrica": nombre,
                "Modelo": vm,
                "Baseline": vb,
                "Mejor": mejor_en(clave, vm, vb),
            }
        )
    return pd.DataFrame(filas)


def kmeans_df(metricas_por_k: list[dict[str, Any]], k_min: int, k_max: int) -> pd.DataFrame:
    """Métricas de K-Means por k, filtradas al rango [k_min, k_max]."""
    df = pd.DataFrame(metricas_por_k)
    if df.empty or "k" not in df:
        return pd.DataFrame(columns=["k", "inercia", "silueta", "davies_bouldin"])
    return df[(df["k"] >= k_min) & (df["k"] <= k_max)].sort_values("k").reset_index(drop=True)


def poder_adquisitivo(historia: list[dict[str, Any]], monto: float) -> pd.DataFrame:
    """Evolución de `monto` ahorrado al inicio de la historia.

    Columnas: fecha, `colchon_real` (poder de compra del dinero guardado sin rendimiento) y
    `cetes_real` (dinero reinvertido mes a mes en CETES 28, descontando inflación).
    """
    df = pd.DataFrame(historia)
    if df.empty or "inpc" not in df or df["inpc"].dropna().empty:
        return pd.DataFrame(columns=["fecha", "colchon_real", "cetes_real"])
    df = df.copy()
    df["fecha"] = pd.to_datetime(df["fecha"])
    df["inpc"] = df["inpc"].ffill()
    df = df.dropna(subset=["inpc"]).reset_index(drop=True)
    base = float(df["inpc"].iloc[0])
    deflactor = df["inpc"] / base
    df["colchon_real"] = monto / deflactor
    tasa = df.get("cetes28", pd.Series(dtype=float)).ffill().fillna(0.0) / 100
    # Crecimiento del mes t usa la tasa vigente en t-1 (sin mirar al futuro).
    crecimiento = (1 + tasa.shift(1).fillna(0.0) / 12).cumprod()
    df["cetes_real"] = monto * crecimiento / deflactor
    return df[["fecha", "colchon_real", "cetes_real"]]


def markdown_seguro(texto: str) -> str:
    """Escapa '$' para que Streamlit no lo interprete como fórmula LaTeX."""
    return texto.replace(r"\$", "$").replace("$", r"\$")


def etiqueta_simulacion(sim: dict[str, Any]) -> str:
    """'SPY · 10,000 USD · 5 años · id 3f2b8c1e' (o '3 meses (corto plazo)')."""
    moneda = "MXN" if sim.get("tasa_anual_pct") is not None else "USD"
    return (
        f"{sim.get('instrumento')} · {float(sim.get('monto', 0)):,.0f} {moneda} · "
        f"{plazo_simulacion(sim)}{' (corto plazo)' if es_corto(sim) else ''} · "
        f"id {str(sim.get('id', ''))[:8]}"
    )
