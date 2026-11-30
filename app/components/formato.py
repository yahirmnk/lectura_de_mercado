"""Funciones puras de formato y transformación (sin Streamlit, fáciles de probar)."""

import math
from datetime import date, datetime
from typing import Any

import pandas as pd

from app.i18n import idioma, nombre_instrumento, t, traducir_api

COBERTURA_NOMINAL = 0.8

PERFILES = ("conservador", "moderado", "agresivo")
# Orden de menor a mayor riesgo de los perfiles que puede devolver el K-Means (k = 3 o k = 6).
ORDEN_PERFILES = (
    "conservador",
    "moderado-conservador",
    "moderado",
    "moderado-agresivo",
    "agresivo",
    "muy agresivo",
)

TIPOS = {
    "indice": "Índice",
    "etf": "ETF",
    "accion": "Acción individual",
    "bancario": "Bancario",
}
HORIZONTE_LARGO = "largo_12m"

NOTA_SESGO_PREDETERMINADA = (
    "Acción individual: esta empresa se eligió sabiendo que hoy es exitosa, así que su "
    "historia puede exagerar el rendimiento esperado y ocultar riesgos (sesgo de "
    "supervivencia: las empresas que fracasaron no aparecen en los datos). Además, invertir "
    "en una sola empresa concentra el riesgo: puede caer mucho más que un índice y tardar "
    "años en recuperarse, o no hacerlo. Compárala con un índice o con CETES."
)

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
    """'1 año', '2.5 años' (o '1 year', '2.5 years')."""
    return t("unidad.anio" if anios == 1 else "unidad.anios", n=f"{anios:g}")


def meses_texto(meses: int | float) -> str:
    """'1 mes', '3 meses' (o '1 month', '3 months')."""
    return t("unidad.mes" if meses == 1 else "unidad.meses", n=f"{meses:g}")


MESES_CORTOS_ES = (
    "ene",
    "feb",
    "mar",
    "abr",
    "may",
    "jun",
    "jul",
    "ago",
    "sep",
    "oct",
    "nov",
    "dic",
)
MESES_CORTOS_EN = (
    "Jan",
    "Feb",
    "Mar",
    "Apr",
    "May",
    "Jun",
    "Jul",
    "Aug",
    "Sep",
    "Oct",
    "Nov",
    "Dec",
)


def _a_fecha(valor: Any) -> date | None:
    """Convierte texto ISO, date, datetime o Timestamp a `date` (None si no se puede)."""
    if valor is None or valor == "":
        return None
    if isinstance(valor, datetime):
        return valor.date()
    if isinstance(valor, date):
        return valor
    try:
        marca = pd.Timestamp(str(valor))
    except (ValueError, TypeError):
        return None
    return None if pd.isna(marca) else marca.date()


def fecha_texto(valor: Any) -> str:
    """'27 nov 2026' (es) / 'Nov 27, 2026' (en); sin fecha válida → el texto original o '—'.

    No depende del locale del sistema.
    """
    f = _a_fecha(valor)
    if f is None:
        return str(valor) if valor else "—"
    if idioma() == "en":
        return f"{MESES_CORTOS_EN[f.month - 1]} {f.day}, {f.year}"
    return f"{f.day} {MESES_CORTOS_ES[f.month - 1]} {f.year}"


def mes_anio(valor: Any) -> str:
    """'nov 2026' (es) / 'Nov 2026' (en)."""
    f = _a_fecha(valor)
    if f is None:
        return str(valor) if valor else "—"
    meses = MESES_CORTOS_EN if idioma() == "en" else MESES_CORTOS_ES
    return f"{meses[f.month - 1]} {f.year}"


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
        return 1.0, t("eje.anios")
    meses = sim.get("plazo_meses")
    if not es_numero(meses):
        meses = round(float(sim.get("plazo_anios") or 0) * 12)
    if meses <= 1:
        return 52.0, t("eje.semanas")
    return 12.0, t("eje.meses")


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


def es_accion(item: dict[str, Any] | None) -> bool:
    """True si el instrumento o la simulación es una acción individual."""
    return bool(item) and item.get("tipo") == "accion"


def instrumento_disponible(inst: dict[str, Any]) -> bool:
    """False solo si la API marca el instrumento como no disponible (API vieja → True)."""
    return inst.get("disponible", True) is not False


def horizonte_permitido(inst: dict[str, Any] | None, clave: str) -> bool:
    """True si el instrumento admite el horizonte `clave`.

    Solo restringe acciones individuales (los demás dependen de la disponibilidad global de
    los modelos cortos). Usa `horizontes` de la API si viene; si no, solo el largo plazo.
    """
    if not inst or not es_accion(inst):
        return True
    lista = inst.get("horizontes")
    if isinstance(lista, list) and lista:
        return clave in lista
    return clave == HORIZONTE_LARGO


def moneda_simulacion(sim: dict[str, Any], inst: dict[str, Any] | None = None) -> str:
    """Moneda de una simulación: la de la API, la del catálogo o, en la API vieja, MXN solo
    para CETES (los únicos con `tasa_anual_pct`)."""
    if sim.get("moneda"):
        return str(sim["moneda"])
    if inst and inst.get("moneda"):
        return str(inst["moneda"])
    return "MXN" if sim.get("tasa_anual_pct") is not None else "USD"


def texto_sesgo(*fuentes: dict[str, Any] | None) -> str:
    """`nota_sesgo` de la primera fuente que la traiga (traducida si es el texto fijo de la
    API), o el texto por defecto en el idioma activo."""
    for f in fuentes:
        if f and isinstance(f.get("nota_sesgo"), str) and f["nota_sesgo"].strip():
            return traducir_api(f["nota_sesgo"].strip())
    return t("sesgo.predeterminada")


def sugerencia_referencia(claves: list[str], monedas: list[str]) -> str:
    """Sugerencia de contra qué comparar una o varias acciones individuales."""
    usd = [c for c, m in zip(claves, monedas, strict=True) if m != "MXN"]
    mxn = [c for c, m in zip(claves, monedas, strict=True) if m == "MXN"]
    partes = []
    if usd:
        partes.append(t("sugerencia.usd", claves=", ".join(usd)))
    if mxn:
        partes.append(t("sugerencia.mxn", claves=", ".join(mxn)))
    return t("sugerencia.texto", partes=t("comun.y").join(partes)) if partes else ""


def perfiles_catalogo(catalogo: list[dict[str, Any]]) -> list[str]:
    """Perfiles presentes en el catálogo, de menor a mayor riesgo (los desconocidos al final)."""
    presentes = {i.get("perfil_riesgo") for i in catalogo if i.get("perfil_riesgo")}
    conocidos = [p for p in ORDEN_PERFILES if p in presentes]
    return conocidos + sorted(presentes - set(ORDEN_PERFILES))


def perfil_texto(perfil: str | None) -> str:
    """Nombre del perfil en el idioma activo ('moderado' → 'moderate'); desconocido = igual."""
    if not perfil:
        return "—"
    clave = f"perfil.{perfil}"
    texto = t(clave)
    return perfil if texto == clave else texto


def nombre_perfil(perfil: str) -> str:
    """'moderado-conservador' → 'Moderado-conservador' (traducido al idioma activo)."""
    texto = perfil_texto(perfil) if perfil else perfil
    return texto[:1].upper() + texto[1:] if texto else texto


def nombre_tipo(tipo: str) -> str:
    """'accion' → 'Acción individual' / 'Single stock'."""
    clave = f"tipo.{tipo}"
    texto = t(clave)
    return tipo if texto == clave else texto


def nombre_metrica(clave: str) -> str:
    """Nombre visible de una métrica del modelo ('pinball_media' → 'Pinball media')."""
    return t(f"metrica.{clave}") if clave in NOMBRES_METRICAS else clave


def etiqueta_instrumento(inst: dict[str, Any]) -> str:
    """'SPY · ETF que replica el S&P 500 (USD)'; las acciones llevan «Acción individual»."""
    extra = t("inst.sufijo_accion") if es_accion(inst) else ""
    nombre = nombre_instrumento(inst.get("nombre", ""))
    return f"{inst['clave']} · {nombre}{extra} ({inst.get('moneda', '')})"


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


def resumen_simulaciones(
    simulaciones: list[dict[str, Any]], catalogo: dict[str, dict[str, Any]] | None = None
) -> pd.DataFrame:
    """Tabla lado a lado de varias simulaciones (para el Comparador).

    `catalogo` (clave → instrumento) da la moneda si la simulación no la trae.
    """
    filas = []
    for s in simulaciones:
        rt = s.get("rendimiento_total") or {}
        inst = (catalogo or {}).get(s.get("instrumento"))
        filas.append(
            {
                t("col.instrumento"): s.get("instrumento"),
                t("col.moneda"): moneda_simulacion(s, inst),
                "P10": s.get("p10"),
                "P50": s.get("p50"),
                "P90": s.get("p90"),
                t("col.rend_p10"): rt.get("p10"),
                t("col.rend_p50"): rt.get("p50"),
                t("col.rend_p90"): rt.get("p90"),
                t("col.anual_p50"): s.get("rendimiento_anualizado_p50"),
                t("col.prob_perdida"): s.get("prob_perdida"),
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
        return t("mejor.empate")
    return t("mejor.modelo") if dm < db else t("mejor.baseline")


def tabla_modelo_vs_baseline(
    metricas_test: dict[str, dict[str, Any]], grupo: str = "global"
) -> pd.DataFrame:
    """Tabla de métricas de test (modelo vs baseline) con la columna 'Mejor'."""
    mod = (metricas_test.get("modelo") or {}).get(grupo) or {}
    base = (metricas_test.get("baseline") or {}).get(grupo) or {}
    filas = []
    for clave in NOMBRES_METRICAS:
        if clave not in mod and clave not in base:
            continue
        vm, vb = mod.get(clave), base.get(clave)
        filas.append(
            {
                t("col.metrica"): nombre_metrica(clave),
                t("col.modelo"): vm,
                t("col.baseline"): vb,
                t("col.mejor"): mejor_en(clave, vm, vb),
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
    return t(
        "sim.etiqueta",
        inst=sim.get("instrumento"),
        monto=f"{float(sim.get('monto', 0)):,.0f}",
        moneda=moneda_simulacion(sim),
        plazo=plazo_simulacion(sim),
        corto=t("sim.corto_sufijo") if es_corto(sim) else "",
        id=str(sim.get("id", ""))[:8],
    )


# --- K-Means y acciones individuales (Modelo) ---


def _primero(d: dict[str, Any], *claves: str) -> Any:
    """Valor de la primera clave presente (y no vacía) en `d`."""
    for c in claves:
        if d.get(c) not in (None, {}, []):
            return d[c]
    return None


def normalizar_kmeans(km: dict[str, Any] | None) -> dict[str, Any]:
    """Unifica el formato de `kmeans` (v2) y `kmeans_acciones` (nuevo) de /modelo/metricas.

    Devuelve {k_elegido, k_optimo_metricas, justificacion_optimo, metricas_por_k, asignacion,
    advertencia, justificacion, variables, version}; `asignacion` siempre es una lista de
    dicts con la clave `instrumento`.
    """
    km = km or {}
    asign = _primero(km, "asignacion", "perfiles_por_instrumento", "perfiles") or []
    if isinstance(asign, dict):
        asign = [
            {"instrumento": k, **(v if isinstance(v, dict) else {"perfil": v})}
            for k, v in asign.items()
        ]
    k = _primero(km, "k_elegido", "k")
    k_opt = km.get("k_optimo_metricas")
    return {
        "k_elegido": int(k) if es_numero(k) else None,
        "k_optimo_metricas": int(k_opt) if es_numero(k_opt) else None,
        "justificacion_optimo": km.get("justificacion_optimo"),
        "metricas_por_k": _primero(km, "metricas_por_k", "metricas") or [],
        "asignacion": [a for a in asign if isinstance(a, dict)],
        "advertencia": km.get("advertencia"),
        "justificacion": km.get("justificacion"),
        "variables": km.get("variables") or [],
        "version": km.get("version"),
    }


def kmeans_vigente(m: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    """K-Means a mostrar: el nuevo con acciones si la API lo trae; si no, el de v2.

    Devuelve (kmeans normalizado, es_nuevo).
    """
    nuevo = normalizar_kmeans(m.get("kmeans_acciones"))
    if nuevo["metricas_por_k"] or nuevo["asignacion"]:
        return nuevo, True
    return normalizar_kmeans(m.get("kmeans")), False


def perfiles_asignacion(asignacion: list[dict[str, Any]]) -> list[str]:
    """Perfiles con columna `prop_<perfil>` en la asignación, de menor a mayor riesgo."""
    presentes = {c[len("prop_") :] for a in asignacion for c in a if c.startswith("prop_")}
    conocidos = [p for p in ORDEN_PERFILES if p in presentes]
    return conocidos + sorted(presentes - set(ORDEN_PERFILES))


NOMBRES_ALTERNATIVAS = {
    "baseline": "(a) Baseline propio",
    "modelo": "(b) Modelo apilado",
    "referencia_indices": "(c) Modelo de índices (solo referencia)",
}


def _test_acciones(acciones: dict[str, Any]) -> dict[str, Any]:
    """Sección de test por acción (acepta `metricas_test` o `test`)."""
    test = _primero(acciones, "metricas_test", "test", "test_por_accion") or {}
    return test if isinstance(test, dict) else {}


def alternativas_acciones(acciones: dict[str, Any]) -> dict[str, str]:
    """{acción: 'modelo'|'baseline'} elegida por validación."""
    alt = _primero(acciones, "alternativa_elegida", "alternativa_por_accion", "eleccion")
    salida = dict(alt) if isinstance(alt, dict) else {}
    for tk, d in _test_acciones(acciones).items():
        if isinstance(d, dict) and d.get("alternativa_elegida") and tk not in salida:
            salida[tk] = d["alternativa_elegida"]
    return {str(k): str(v) for k, v in salida.items()}


def alternativa_texto(alternativa: str | None) -> str:
    """'modelo' → 'modelo' / 'model' (nombre corto de la alternativa elegida)."""
    if not alternativa:
        return "—"
    clave = f"alt.valor.{alternativa}"
    texto = t(clave)
    return alternativa if texto == clave else texto


def tabla_acciones_validacion(acciones: dict[str, Any]) -> pd.DataFrame:
    """Pinball media de validación por acción y alternativa, con la elegida marcada."""
    val = _primero(acciones, "metricas_validacion", "validacion") or {}
    elegidas = alternativas_acciones(acciones)
    filas = []
    for accion, alts in val.items() if isinstance(val, dict) else []:
        if not isinstance(alts, dict):
            continue
        fila: dict[str, Any] = {
            t("acc.col.accion"): t("acc.global") if accion == "global" else accion
        }
        for clave in NOMBRES_ALTERNATIVAS:
            fila[t(f"alt.{clave}")] = numero((alts.get(clave) or {}).get("pinball_media"), 4)
        elegida = elegidas.get(accion)
        fila[t("acc.col.elegida_validacion")] = (
            f"★ {alternativa_texto(elegida)}" if elegida else "—"
        )
        filas.append(fila)
    return pd.DataFrame(filas)


def filas_test_acciones(acciones: dict[str, Any]) -> list[dict[str, Any]]:
    """Test único por acción: alternativa elegida, métricas del modelo y del baseline."""
    elegidas = alternativas_acciones(acciones)
    filas = []
    for accion, d in _test_acciones(acciones).items():
        if accion == "global" or not isinstance(d, dict):
            continue
        filas.append(
            {
                "accion": accion,
                "elegida": d.get("alternativa_elegida") or elegidas.get(accion),
                "modelo": d.get("modelo") or {},
                "baseline": d.get("baseline") or {},
            }
        )
    return filas


def tabla_acciones_test(acciones: dict[str, Any]) -> pd.DataFrame:
    """Tabla del test único por acción: modelo vs baseline (pinball, RMSE, R², cobertura)."""
    filas = []
    for f in filas_test_acciones(acciones):
        mod, base = f["modelo"], f["baseline"]
        vm, vb = mod.get("pinball_media"), base.get("pinball_media")
        veredicto = mejor_en("pinball_media", vm, vb) if mod else t("acc.usa_baseline")
        elegida = f"★ {alternativa_texto(f['elegida'])}" if f["elegida"] else "—"
        filas.append(
            {
                t("acc.col.accion"): f["accion"],
                t("acc.col.elegida"): elegida,
                t("acc.col.pinball_modelo"): numero(vm, 4),
                t("acc.col.pinball_baseline"): numero(vb, 4),
                t("acc.col.mejor_test"): veredicto,
                t("acc.col.rmse_modelo"): numero(mod.get("rmse_log"), 4),
                t("acc.col.rmse_baseline"): numero(base.get("rmse_log"), 4),
                t("acc.col.r2_modelo"): numero(mod.get("r2_log"), 3),
                t("acc.col.r2_baseline"): numero(base.get("r2_log"), 3),
                t("acc.col.cob_modelo"): pct(mod.get("cobertura_p10_p90"), 1),
                t("acc.col.cob_baseline"): pct(base.get("cobertura_p10_p90"), 1),
            }
        )
    return pd.DataFrame(filas)


def lectura_acciones(acciones: dict[str, Any]) -> list[str]:
    """Lectura honesta por acción, derivada de los números (no de un texto fijo)."""
    lineas = []
    for f in filas_test_acciones(acciones):
        a, mod, base = f["accion"], f["modelo"], f["baseline"]
        vm, vb = mod.get("pinball_media"), base.get("pinball_media")
        if f["elegida"] == "baseline" or not mod:
            lineas.append(t("acc.lectura.baseline", a=a, vb=numero(vb, 4)))
            continue
        veredicto = mejor_en("pinball_media", vm, vb)
        vm_t, vb_t = numero(vm, 4), numero(vb, 4)
        if veredicto.startswith("▲"):
            mejora = (1 - vm / vb) if es_numero(vb) and vb else None
            lineas.append(t("acc.lectura.gana", a=a, vm=vm_t, vb=vb_t, mejora=pct(mejora, 0)))
        elif veredicto.startswith("▼"):
            peor = (vm / vb - 1) if es_numero(vb) and vb else None
            lineas.append(t("acc.lectura.pierde", a=a, vm=vm_t, vb=vb_t, peor=pct(peor, 0)))
        else:
            lineas.append(t("acc.lectura.empate", a=a))
    return lineas


def notas_texto(valor: Any) -> list[str]:
    """Normaliza `notas` (texto, lista o dict) a una lista de textos."""
    if isinstance(valor, str):
        return [valor] if valor.strip() else []
    if isinstance(valor, list):
        return [str(v) for v in valor if v]
    if isinstance(valor, dict):
        return [str(v) for v in valor.values() if v]
    return []
