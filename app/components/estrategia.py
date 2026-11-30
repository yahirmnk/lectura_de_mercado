"""Lógica y figuras de la página Estrategia (backtest de la señal P10, ADR-008).

Funciones puras (sin llamadas a Streamlit) para poder probarlas: nombres, periodos,
episodios fuera del mercado, tabla de métricas con ▲▼ frente a comprar y mantener, lectura
honesta generada desde los números y las figuras Plotly (curva de capital y rejilla).
"""

from typing import Any

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from app.components.formato import es_numero, mes_anio, numero, pct
from app.components.theme import COLORES, estilo_figura, formato_fecha_plotly
from app.i18n import t

NOMBRES_ACTIVO = {"^GSPC": "S&P 500", "^IXIC": "Nasdaq"}
ACTIVOS_PREDETERMINADOS = ("^GSPC", "^IXIC")
MONEDAS = ("MXN", "USD")
PERIODOS = {
    "ambos": "Validación + test",
    "validacion": "Validación (elección del umbral)",
    "test": "Test (evaluado una sola vez)",
}
NOMBRES_PERIODO = {"validacion": "Validación", "test": "Test"}
SERIES = {
    "estrategia": "Estrategia P10",
    "comprar_mantener": "Comprar y mantener",
    "cetes": "100 % CETES",
}
HORIZONTES_TEXTO = {"1m": "1 mes", "3m": "3 meses"}
HORIZONTES_MESES = {"1m": 1, "3m": 3}

# Métrica → (nombre visible, dirección "mejor": +1 mayor, -1 menor, 0 sin juicio, formato).
METRICAS_TABLA: dict[str, tuple[str, int, str]] = {
    "rendimiento_anualizado": ("Rendimiento anualizado", 1, "pct"),
    "volatilidad_anualizada": ("Volatilidad anualizada", -1, "pct_sin_signo"),
    "sharpe": ("Sharpe (sobre CETES)", 1, "num"),
    "caida_maxima": ("Caída máxima", 1, "pct"),
    "operaciones": ("Operaciones", 0, "ent"),
    "pct_meses_invertido": ("% de meses invertido", 0, "pct0"),
    "rendimiento_acumulado": ("Rendimiento acumulado", 1, "pct"),
}
# Diferencias menores a esto se consideran empate (los cálculos son deterministas).
TOLERANCIA = 1e-6
TOLERANCIA_REND = 5e-5  # 0.005 puntos porcentuales anuales
MAX_OPERACIONES_FILTRO = 2.0  # operaciones/año que todavía se leen como "filtro de estrés"


def nombre_activo(ticker: str) -> str:
    """'^GSPC' → 'S&P 500' (nombres genéricos)."""
    return NOMBRES_ACTIVO.get(ticker, ticker)


def nombre_periodo(periodo: str) -> str:
    """'validacion' → 'Validación' / 'Validation'."""
    return t(f"est.nombre.{periodo}") if periodo in NOMBRES_PERIODO else periodo


def etiqueta_periodo(periodo: str) -> str:
    """Etiqueta del selector de periodo en el idioma activo."""
    return t(f"est.periodo.{periodo}") if periodo in PERIODOS else periodo


def nombre_serie(serie: str) -> str:
    """'comprar_mantener' → 'Comprar y mantener' / 'Buy and hold'."""
    return t(f"est.serie.{serie}") if serie in SERIES else serie


def horizonte_texto(horizonte: str | None) -> str:
    """'1m' → '1 mes' / '1 month'."""
    meses = HORIZONTES_MESES.get(horizonte or "")
    if meses is None:
        return horizonte or "—"
    return t("unidad.mes" if meses == 1 else "unidad.meses", n=meses)


def periodos_seleccionados(periodo: str) -> list[str]:
    """'ambos' → ['validacion', 'test']; otro → [periodo]."""
    return ["validacion", "test"] if periodo == "ambos" else [periodo]


def mes_texto(fecha: Any) -> str:
    """'2009-01-30' → 'ene 2009' / 'Jan 2009'."""
    return mes_anio(fecha)


def fraccion_meses(valor: Any) -> float | None:
    """Fracción de meses invertido; acepta 0–1 o 0–100 por robustez."""
    if not es_numero(valor):
        return None
    return valor / 100 if valor > 1.0 else float(valor)


def curva_df(puntos: list[dict[str, Any]] | None) -> pd.DataFrame:
    """Lista de puntos mensuales → DataFrame ordenado por fecha (vacío si no hay datos)."""
    columnas = ["fecha", *SERIES, "invertido"]
    df = pd.DataFrame(puntos or [])
    if df.empty or "fecha" not in df:
        return pd.DataFrame(columns=columnas)
    for col in columnas:
        if col not in df:
            df[col] = None
    df["fecha"] = pd.to_datetime(df["fecha"], errors="coerce")
    df = df.dropna(subset=["fecha"]).sort_values("fecha").reset_index(drop=True)
    for col in SERIES:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return df[columnas]


def en_cetes(invertido: Any) -> bool:
    """True solo si `invertido` es un booleano falso (None/NaN = sin posición definida)."""
    return isinstance(invertido, bool | np.bool_) and not bool(invertido)


def episodios_fuera(df: pd.DataFrame) -> list[dict[str, Any]]:
    """Rachas de meses en CETES (`invertido is False`).

    Cada episodio trae `senal_desde` (cierre de mes en que se decidió salir, el punto previo),
    `desde`/`hasta` (meses en CETES) y `meses`. Un `invertido` nulo no cuenta como salida.
    """
    episodios: list[dict[str, Any]] = []
    if df.empty:
        return episodios
    actual: dict[str, Any] | None = None
    fechas = list(df["fecha"])
    for i, (fecha, inv) in enumerate(zip(fechas, df["invertido"], strict=True)):
        if en_cetes(inv):
            if actual is None:
                previo = fechas[i - 1] if i > 0 else fecha
                actual = {"senal_desde": previo, "desde": fecha, "hasta": fecha, "meses": 0}
                episodios.append(actual)
            actual["hasta"] = fecha
            actual["meses"] += 1
        else:
            actual = None
    return episodios


def texto_episodio(ep: dict[str, Any]) -> str:
    """'3 meses en CETES (ene 2009 a mar 2009; señal al cierre de dic 2008)'."""
    meses = ep["meses"]
    rango = (
        mes_texto(ep["desde"])
        if meses == 1
        else t("est.rango", a=mes_texto(ep["desde"]), b=mes_texto(ep["hasta"]))
    )
    unidad = t("est.unidad.mes" if meses == 1 else "est.unidad.meses")
    return t(
        "est.episodio", n=meses, unidad=unidad, rango=rango, senal=mes_texto(ep["senal_desde"])
    )


def comparar(valor: Any, referencia: Any, direccion: int, tol: float = TOLERANCIA) -> str:
    """'▲ mejor' / '▼ peor' / '= igual' frente a la referencia; '' si no aplica."""
    if direccion == 0 or not es_numero(valor) or not es_numero(referencia):
        return ""
    diferencia = (valor - referencia) * direccion
    if abs(valor - referencia) <= tol:
        return t("est.cmp.igual")
    return t("est.cmp.mejor") if diferencia > 0 else t("est.cmp.peor")


def formato_metrica(valor: Any, tipo: str) -> str:
    """Formato de una celda de la tabla de métricas."""
    if tipo == "pct":
        return pct(valor, 2, signo=es_numero(valor) and valor != 0)
    if tipo == "pct_sin_signo":
        return pct(valor, 2)
    if tipo == "pct0":
        return pct(fraccion_meses(valor), 0)
    if tipo == "ent":
        return numero(valor, 0)
    return numero(valor, 2)


def tabla_metricas(periodo: dict[str, Any] | None) -> pd.DataFrame:
    """Tabla métrica × alternativa con ▲▼ respecto a comprar y mantener.

    Filas: métricas; columnas: las tres alternativas. Comprar y mantener es la referencia.
    """
    periodo = periodo or {}
    ref = periodo.get("comprar_mantener") or {}
    filas = []
    for clave, (_, direccion, tipo) in METRICAS_TABLA.items():
        fila: dict[str, str] = {t("col.metrica"): t(f"est.metrica.{clave}")}
        for serie in SERIES:
            etiqueta = nombre_serie(serie)
            datos = periodo.get(serie) or {}
            valor = datos.get(clave)
            texto = formato_metrica(valor, tipo)
            if serie != "comprar_mantener":
                juicio = comparar(valor, ref.get(clave), direccion)
                texto = f"{texto}  {juicio}" if juicio else texto
            fila[etiqueta] = texto
        filas.append(fila)
    return pd.DataFrame(filas)


def veredicto(periodo: dict[str, Any] | None) -> str:
    """'empata' | 'gana' | 'pierde' | 'sin datos' de la estrategia contra comprar y mantener.

    Empate si rendimiento anualizado y Sharpe coinciden (tolerancia); si no, decide el Sharpe
    (riesgo ajustado) y, a falta de Sharpe, el rendimiento.
    """
    periodo = periodo or {}
    e = periodo.get("estrategia") or {}
    b = periodo.get("comprar_mantener") or {}
    re_, rb = e.get("rendimiento_anualizado"), b.get("rendimiento_anualizado")
    se, sb = e.get("sharpe"), b.get("sharpe")
    if not es_numero(re_) or not es_numero(rb):
        return "sin datos"
    mismo_rend = abs(re_ - rb) <= TOLERANCIA_REND
    mismo_sharpe = not (es_numero(se) and es_numero(sb)) or abs(se - sb) <= 0.005
    if mismo_rend and mismo_sharpe:
        return "empata"
    if es_numero(se) and es_numero(sb) and abs(se - sb) > 0.005:
        return "gana" if se > sb else "pierde"
    return "gana" if re_ > rb else "pierde"


def _vs_cetes(periodo: dict[str, Any]) -> str:
    """Frase sobre si estrategia y comprar y mantener superan a CETES."""
    c = (periodo.get("cetes") or {}).get("rendimiento_anualizado")
    e = (periodo.get("estrategia") or {}).get("rendimiento_anualizado")
    b = (periodo.get("comprar_mantener") or {}).get("rendimiento_anualizado")
    if not all(es_numero(x) for x in (c, e, b)):
        return ""
    if e > c and b > c:
        return t("est.cetes.ambas", c=pct(c, 2))
    if e <= c and b <= c:
        return t("est.cetes.ninguna", c=pct(c, 2))
    ganadora = nombre_serie("estrategia" if e > c else "comprar_mantener")
    return t("est.cetes.solo", g=ganadora, c=pct(c, 2))


def lectura_periodo(
    nombre: str,
    periodo: dict[str, Any] | None,
    curva: pd.DataFrame,
    es_validacion: bool = False,
) -> tuple[str, str]:
    """(texto, tipo de nota) con la lectura honesta de un periodo, generada desde los números.

    `es_validacion` agrega la advertencia de que el umbral se eligió en ese mismo periodo.
    """
    periodo = periodo or {}
    e = periodo.get("estrategia") or {}
    b = periodo.get("comprar_mantener") or {}
    v = veredicto(periodo)
    if v == "sin datos":
        return t("est.lec.sin", p=nombre), "aviso"
    episodios = episodios_fuera(curva)
    rango = f"{mes_texto(periodo['inicio']) if periodo.get('inicio') else '—'} → " + (
        mes_texto(periodo["fin"]) if periodo.get("fin") else "—"
    )
    partes = [
        t("est.lec.cabecera", p=nombre, rango=rango, n=periodo.get("n_meses") or len(curva) or "—")
    ]
    detalle = t(
        "est.lec.detalle",
        se=numero(e.get("sharpe")),
        sb=numero(b.get("sharpe")),
        ce=pct(e.get("caida_maxima"), 1),
        cb=pct(b.get("caida_maxima"), 1),
    )
    partes.append(t({"empata": "est.lec.empata", "gana": "est.lec.gana"}.get(v, "est.lec.pierde")))
    partes.append(detalle)
    if not episodios:
        if fraccion_meses(e.get("pct_meses_invertido")) in (None, 1.0) or not len(curva):
            partes.append(t("est.lec.nunca"))
    elif len(episodios) == 1:
        partes.append(t("est.lec.una", ep=texto_episodio(episodios[0])))
        if v != "empata":
            partes.append(t("est.lec.diferencia"))
    else:
        meses = sum(ep["meses"] for ep in episodios)
        partes.append(
            t("est.lec.varias", n=len(episodios), m=meses, ep=texto_episodio(episodios[0]))
        )
    partes.append(_vs_cetes(periodo))
    if es_validacion and v == "gana":
        partes.append(t("est.lec.ojo"))
    tipo = {"empata": "info", "gana": "sube", "pierde": "baja"}[v]
    return " ".join(p for p in partes if p), tipo


def es_filtro_estres(datos: dict[str, Any]) -> bool:
    """True si la estrategia casi nunca opera (pocas salidas): filtro de estrés, no timing."""
    validacion = ((datos.get("metricas") or {}).get("validacion") or {}).get("estrategia") or {}
    por_anio = validacion.get("operaciones_por_anio")
    invertido = fraccion_meses(validacion.get("pct_meses_invertido"))
    if not es_numero(por_anio):
        return False
    return por_anio <= MAX_OPERACIONES_FILTRO and (invertido is None or invertido >= 0.9)


def rejilla_df(rejilla: Any) -> pd.DataFrame:
    """Rejilla de validación normalizada (horizonte, umbral, sharpe, operaciones, puntaje).

    Tolera lista vacía, claves faltantes o extra, y un dict por ticker. Devuelve vacío si no
    hay umbral ni alguna métrica que graficar.
    """
    if isinstance(rejilla, dict):
        rejilla = [fila for filas in rejilla.values() if isinstance(filas, list) for fila in filas]
    df = pd.DataFrame([f for f in (rejilla or []) if isinstance(f, dict)])
    if df.empty or "umbral" not in df or not ({"sharpe", "puntaje"} & set(df.columns)):
        return pd.DataFrame()
    if "horizonte" not in df:
        df["horizonte"] = "—"
    for col in ("umbral", "sharpe", "puntaje", "operaciones"):
        if col in df:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df.dropna(subset=["umbral"]).sort_values(["horizonte", "umbral"])


def _rgba(hex_color: str, alfa: float) -> str:
    """'#22D3EE' → 'rgba(34,211,238,alfa)'."""
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i : i + 2], 16) for i in (0, 2, 4))
    return f"rgba({r},{g},{b},{alfa})"


# Serie → (clave de color de la paleta activa, guion, ancho).
ESTILO_SERIE = {
    "estrategia": ("acento", "solid", 3.0),
    "comprar_mantener": ("texto", "dash", 2.0),
    "cetes": ("info", "dot", 2.0),
}


def curva_capital(
    curvas: dict[str, list[dict[str, Any]]], periodos: list[str], moneda: str
) -> go.Figure:
    """Curva de capital base 100 de las tres alternativas.

    Sombrea los meses en CETES (además marca con ■ sobre la curva) y, si hay dos periodos,
    encadena el test al último valor de validación y traza la línea que los separa.
    """
    fig = go.Figure()
    factores = dict.fromkeys(SERIES, 1.0)
    inicio_test = None
    primera_marca = True
    for n, periodo in enumerate(periodos):
        df = curva_df(curvas.get(periodo))
        if df.empty:
            continue
        nombre_p = nombre_periodo(periodo)
        if periodo == "test" and len(periodos) > 1:
            inicio_test = df["fecha"].iloc[0]
        for serie in SERIES:
            etiqueta = nombre_serie(serie)
            color, guion, ancho = ESTILO_SERIE[serie]
            y = df[serie] * factores[serie]
            fig.add_trace(
                go.Scatter(
                    x=df["fecha"],
                    y=y,
                    mode="lines",
                    line=dict(color=COLORES[color], dash=guion, width=ancho),
                    name=etiqueta,
                    legendgroup=serie,
                    showlegend=n == 0,
                    hovertemplate=t("est.graf.hover", serie=etiqueta, p=nombre_p),
                )
            )
        for ep in episodios_fuera(df):
            fig.add_vrect(
                x0=ep["senal_desde"],
                x1=ep["hasta"],
                fillcolor=_rgba(COLORES["aviso"], 0.14),
                line_width=0,
                layer="below",
            )
        fuera = df[df["invertido"].apply(en_cetes)]
        if not fuera.empty:
            fig.add_trace(
                go.Scatter(
                    x=fuera["fecha"],
                    y=fuera["estrategia"] * factores["estrategia"],
                    mode="markers",
                    marker=dict(
                        symbol="square",
                        size=8,
                        color=COLORES["aviso"],
                        line=dict(color=COLORES["fondo"], width=1),
                    ),
                    name=t("est.graf.fuera"),
                    legendgroup="fuera",
                    showlegend=primera_marca,
                    customdata=[mes_texto(f) for f in fuera["fecha"]],
                    hovertemplate=t("est.graf.fuera_hover"),
                )
            )
            primera_marca = False
        # El test continúa desde el último valor de validación (base 100 = capital inicial).
        for serie in SERIES:
            ultimo = df[serie].dropna()
            if not ultimo.empty:
                factores[serie] = factores[serie] * float(ultimo.iloc[-1]) / 100.0
    if inicio_test is not None:
        fig.add_shape(
            type="line",
            x0=inicio_test,
            x1=inicio_test,
            y0=0,
            y1=1,
            yref="paper",
            line=dict(color=COLORES["tenue"], dash="dash", width=1.5),
        )
        fig.add_annotation(
            x=inicio_test,
            y=1,
            yref="paper",
            text=t("est.graf.inicio_test"),
            showarrow=False,
            xanchor="right",
            yanchor="top",
            font=dict(color=COLORES["tenue"], size=11),
        )
    escala = "log" if len(periodos) > 1 else "linear"
    fig.update_yaxes(title=t("est.graf.capital", moneda=moneda), type=escala, tickformat=",.0f")
    fig.update_xaxes(
        title=t("est.graf.fin_mes"), tickformat="%Y", hoverformat=formato_fecha_plotly()
    )
    return estilo_figura(fig, 470)


def rejilla_figura(
    df: pd.DataFrame,
    umbral_elegido: float | None,
    horizonte_elegido: str | None,
    sharpe_referencia: float | None,
) -> go.Figure:
    """Sharpe de validación por umbral (una línea por horizonte) con la elección marcada."""
    fig = go.Figure()
    simbolos = ("circle", "diamond", "square", "triangle-up")
    guiones = ("solid", "dash", "dot", "dashdot")
    metrica = "sharpe" if "sharpe" in df else "puntaje"
    for i, (horizonte, grupo) in enumerate(df.groupby("horizonte", sort=True)):
        elegido = horizonte == horizonte_elegido
        operaciones = (
            grupo["operaciones"].fillna(-1).astype(int).astype(str).replace("-1", "—")
            if "operaciones" in grupo
            else pd.Series(["—"] * len(grupo), index=grupo.index)
        )
        fig.add_trace(
            go.Scatter(
                x=grupo["umbral"] * 100,
                y=grupo[metrica],
                mode="lines+markers",
                line=dict(
                    color=COLORES["acento"] if elegido else COLORES["tenue"],
                    dash=guiones[i % len(guiones)],
                    width=2.5 if elegido else 1.5,
                ),
                marker=dict(symbol=simbolos[i % len(simbolos)], size=6),
                name=t("est.graf.horizonte", h=horizonte_texto(str(horizonte)))
                + (t("est.graf.elegido") if elegido else ""),
                customdata=operaciones,
                hovertemplate=t("est.graf.hover_rejilla"),
            )
        )
    if es_numero(umbral_elegido):
        fig.add_vline(x=umbral_elegido * 100, line=dict(color=COLORES["sube"], dash="dot"))
        fig.add_annotation(
            x=umbral_elegido * 100,
            y=1,
            yref="paper",
            text=t("est.graf.elegido_ann", u=f"{umbral_elegido * 100:.1f}"),
            showarrow=False,
            xanchor="left",
            yanchor="top",
            font=dict(color=COLORES["sube"], size=11),
        )
    if es_numero(sharpe_referencia):
        fig.add_hline(y=sharpe_referencia, line=dict(color=COLORES["texto"], dash="dash"))
        fig.add_annotation(
            x=0,
            xref="paper",
            y=sharpe_referencia,
            text=t("est.graf.cm", s=f"{sharpe_referencia:.2f}"),
            showarrow=False,
            xanchor="left",
            yanchor="bottom",
            font=dict(color=COLORES["texto"], size=11),
        )
    titulo = t("est.graf.sharpe_val" if metrica == "sharpe" else "est.graf.puntaje_val")
    fig.update_xaxes(title=t("est.graf.umbral"), ticksuffix="%")
    fig.update_yaxes(title=titulo)
    fig.update_layout(hovermode="closest")
    return estilo_figura(fig, 380)
