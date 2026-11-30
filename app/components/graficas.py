"""Figuras Plotly de ProyectaIA (paleta del modo activo, fondo transparente).

Los textos (ejes, leyendas, hover) salen de `app.i18n` y los colores de `COLORES`, que
siempre devuelve la paleta del modo activo (oscuro o claro).
"""

from typing import Any

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from app.components.formato import (
    COBERTURA_NOMINAL,
    ORDEN_PERFILES,
    curva_inflacion,
    eje_tiempo,
    nombre_perfil,
    perfil_texto,
    perfiles_asignacion,
    trayectorias_df,
)
from app.components.theme import (
    COLORES,
    COLORES_PERFIL,
    estilo_figura,
    formato_fecha_plotly,
    paleta_extra,
)
from app.i18n import t

COLOR_PERFIL = COLORES_PERFIL
# Forma y patrón distintos por perfil: el color no es la única señal.
SIMBOLO_PERFIL = {
    "conservador": "circle",
    "moderado-conservador": "square",
    "moderado": "diamond",
    "moderado-agresivo": "triangle-up",
    "agresivo": "triangle-down",
    "muy agresivo": "star",
}
GLIFO_SIMBOLO = {
    "circle": "●",
    "square": "■",
    "diamond": "◆",
    "triangle-up": "▲",
    "triangle-down": "▼",
    "star": "★",
    "cross": "+",
    "x": "×",
    "circle-open": "○",
    "square-open": "□",
}
SIMBOLOS_EXTRA = ("cross", "x", "circle-open", "square-open")
PATRON_PERFIL = {
    "conservador": "",
    "moderado-conservador": ".",
    "moderado": "/",
    "moderado-agresivo": "\\",
    "agresivo": "x",
    "muy agresivo": "+",
}
PATRONES_EXTRA = ("-", "|", "")


def _color_modelo() -> str:
    """Color de la serie «modelo» (acento morado del modo activo)."""
    return COLORES["acento"]


def _color_baseline() -> str:
    """Color de la serie «baseline» (texto tenue del modo activo)."""
    return COLORES["tenue"]


def estilo_perfil(perfil: str) -> tuple[str, str, str]:
    """(color, símbolo Plotly, patrón de barras) de un perfil; extensible a perfiles nuevos.

    Los perfiles desconocidos reciben de forma estable colores y formas de reserva.
    """
    if perfil in COLOR_PERFIL:
        return COLOR_PERFIL[perfil], SIMBOLO_PERFIL[perfil], PATRON_PERFIL[perfil]
    if perfil == "sin perfil":
        return COLORES["tenue"], "x", ""
    i = sum(ord(c) for c in perfil)
    extra = paleta_extra()
    return (
        extra[i % len(extra)],
        SIMBOLOS_EXTRA[i % len(SIMBOLOS_EXTRA)],
        PATRONES_EXTRA[i % len(PATRONES_EXTRA)],
    )


def leyenda_perfiles(perfiles: list[str]) -> str:
    """'● conservador, ■ moderado-conservador, …' para explicar las formas en texto."""
    return ", ".join(
        f"{GLIFO_SIMBOLO.get(estilo_perfil(p)[1], '•')} {perfil_texto(p)}" for p in perfiles
    )


def _orden_perfil(perfil: str) -> int:
    """Posición del perfil de menor a mayor riesgo (desconocidos al final)."""
    return ORDEN_PERFILES.index(perfil) if perfil in ORDEN_PERFILES else len(ORDEN_PERFILES)


def _rgba(hex_color: str, alfa: float) -> str:
    """'#22D3EE' → 'rgba(34,211,238,alfa)'."""
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i : i + 2], 16) for i in (0, 2, 4))
    return f"rgba({r},{g},{b},{alfa})"


def abanico(
    sim: dict[str, Any],
    inflacion_anual: float | None = None,
    comparacion: dict[str, Any] | None = None,
    mostrar_muestras: bool = False,
    moneda: str = "USD",
) -> go.Figure:
    """Abanico P10–P90 en el tiempo con la mediana, el monto, la inflación y CETES.

    El eje X va en años (largo plazo), meses (3 meses) o semanas (1 mes); `t` de la API
    siempre viene en años.
    """
    df = trayectorias_df(sim)
    factor, titulo_x = eje_tiempo(sim)
    anios = list(df["t"])  # la inflación se calcula en años
    df["t"] = df["t"] * factor
    fig = go.Figure()
    if mostrar_muestras:
        for i, tray in enumerate((sim.get("trayectorias") or {}).get("muestras", [])[:30]):
            fig.add_trace(
                go.Scatter(
                    x=df["t"],
                    y=tray,
                    mode="lines",
                    line=dict(color=_rgba(COLORES["acento"], 0.14), width=1),
                    hoverinfo="skip",
                    showlegend=i == 0,
                    name=t("graf.trayectorias"),
                    legendgroup="muestras",
                )
            )
    fig.add_trace(
        go.Scatter(x=df["t"], y=df["p90"], line=dict(width=0), hoverinfo="skip", showlegend=False)
    )
    fig.add_trace(
        go.Scatter(
            x=df["t"],
            y=df["p10"],
            fill="tonexty",
            fillcolor=_rgba(COLORES["acento"], 0.18),
            line=dict(width=0),
            name=t("graf.rango"),
            hoverinfo="skip",
        )
    )
    for col, nombre, color, guion in (
        ("p90", t("graf.p90"), COLORES["sube"], "dot"),
        ("p10", t("graf.p10"), COLORES["baja"], "dot"),
    ):
        fig.add_trace(
            go.Scatter(
                x=df["t"],
                y=df[col],
                mode="lines+markers",
                line=dict(color=color, width=1.4, dash=guion),
                marker=dict(size=5),
                name=nombre,
                hovertemplate="%{y:$,.0f}",
            )
        )
    fig.add_trace(
        go.Scatter(
            x=df["t"],
            y=df["p50"],
            mode="lines+markers",
            line=dict(color=COLORES["texto"], width=3),
            marker=dict(size=7),
            name=t("graf.p50"),
            hovertemplate="%{y:$,.0f}",
        )
    )
    curva = curva_inflacion(float(sim["monto"]), inflacion_anual, anios)
    if curva is not None:
        fig.add_trace(
            go.Scatter(
                x=df["t"],
                y=curva,
                mode="lines",
                line=dict(color=COLORES["aviso"], dash="dash", width=2),
                name=t("graf.inflacion"),
                hovertemplate="%{y:$,.0f}",
            )
        )
    if comparacion is not None:
        dc = trayectorias_df(comparacion)
        dc["t"] = dc["t"] * factor
        fig.add_trace(
            go.Scatter(
                x=dc["t"],
                y=dc["p50"],
                mode="lines+markers",
                line=dict(color=COLORES["info"], dash="longdash", width=2),
                marker=dict(symbol="square", size=6),
                name=t("graf.cetes"),
                hovertemplate="%{y:$,.0f}",
            )
        )
    fig.add_hline(
        y=float(sim["monto"]),
        line=dict(color=COLORES["tenue"], dash="dot"),
        annotation_text=t("graf.monto_inicial"),
        annotation_position="bottom right",
        annotation_font_color=COLORES["tenue"],
    )
    dtick = 1 if (factor != 1.0 or len(df) <= 12) else None
    fig.update_xaxes(title=titulo_x, dtick=dtick)
    fig.update_yaxes(title=t("graf.valor", moneda=moneda), tickprefix="$", tickformat=",.0f")
    fig = estilo_figura(fig, 480)
    # Leyenda larga en dos renglones y margen derecho para la etiqueta «Monto inicial».
    fig.update_layout(margin=dict(t=70, r=48))
    return fig


def rango_escenarios(simulaciones: list[dict[str, Any]]) -> go.Figure:
    """Rendimiento total P10 / P50 / P90 por instrumento (barras de rango)."""
    fig = go.Figure()
    nombres = [s["instrumento"] for s in simulaciones]
    rt = [s.get("rendimiento_total") or {} for s in simulaciones]
    p10 = [r.get("p10", 0) * 100 for r in rt]
    p50 = [r.get("p50", 0) * 100 for r in rt]
    p90 = [r.get("p90", 0) * 100 for r in rt]
    fig.add_trace(
        go.Bar(
            y=nombres,
            x=[b - a for a, b in zip(p10, p90, strict=True)],
            base=p10,
            orientation="h",
            marker=dict(color=_rgba(COLORES["acento"], 0.25), line=dict(color=COLORES["acento"])),
            name=t("graf.rango_corto"),
            hovertemplate="P10 %{base:.1f}% → P90 %{x:.1f} pts<extra></extra>",
        )
    )
    fig.add_trace(
        go.Scatter(
            y=nombres,
            x=p50,
            mode="markers+text",
            marker=dict(color=COLORES["texto"], size=12, symbol="line-ns-open", line_width=3),
            text=[f"{v:+.1f}%" for v in p50],
            textposition="top center",
            textfont=dict(color=COLORES["texto"]),
            name=t("graf.central"),
            hovertemplate="P50 %{x:.1f}%<extra></extra>",
        )
    )
    fig.add_vline(x=0, line=dict(color=COLORES["tenue"], dash="dot"))
    fig.update_xaxes(title=t("graf.rend_total_eje"), ticksuffix="%")
    fig.update_layout(hovermode="closest")
    return estilo_figura(fig, max(260, 70 * len(nombres) + 120))


def mapa_riesgo(instrumentos: list[dict[str, Any]]) -> go.Figure:
    """Volatilidad vs rendimiento anual histórico, color y forma por perfil (K-Means)."""
    fig = go.Figure()
    df = pd.DataFrame(instrumentos)
    if df.empty:
        return estilo_figura(fig, 440)
    df["perfil_riesgo"] = df["perfil_riesgo"].fillna("sin perfil")
    orden = sorted(df["perfil_riesgo"].unique(), key=lambda p: (_orden_perfil(p), p))
    for perfil in orden:
        grupo = df[df["perfil_riesgo"] == perfil]
        color, simbolo, _ = estilo_perfil(perfil)
        fig.add_trace(
            go.Scatter(
                x=grupo["volatilidad_anual"] * 100,
                y=grupo["rendimiento_anual"] * 100,
                mode="markers+text",
                text=grupo["clave"],
                textposition="top center",
                textfont=dict(color=COLORES["texto"]),
                cliponaxis=False,  # que la etiqueta del punto más alto no se recorte
                marker=dict(
                    size=16,
                    color=color,
                    symbol=simbolo,
                    line=dict(color=COLORES["fondo"], width=1.5),
                ),
                name=t("graf.perfil", perfil=perfil_texto(perfil)),
                customdata=grupo[["sharpe", "drawdown_maximo", "nombre"]].fillna(0).values,
                hovertemplate=t("graf.hover_mapa"),
            )
        )
    x = df["volatilidad_anual"].dropna() * 100
    y = df["rendimiento_anual"].dropna() * 100
    if not x.empty and not y.empty:
        # Margen proporcional al rango: arriba deja lugar a la etiqueta del punto más alto
        # (p. ej. NVDA, muy por encima del resto) y a la derecha al marcador más volátil.
        alto, ancho = max(y.max() - y.min(), 1.0), max(x.max() - x.min(), 1.0)
        fig.update_xaxes(range=[min(-2.0, x.min() - 2), x.max() + max(3.0, 0.08 * ancho)])
        fig.update_yaxes(range=[y.min() - max(1.5, 0.06 * alto), y.max() + max(3.0, 0.14 * alto)])
    fig.update_xaxes(title=t("graf.riesgo_eje"), ticksuffix="%")
    fig.update_yaxes(title=t("graf.rend_eje"), ticksuffix="%")
    fig.update_layout(hovermode="closest")
    return estilo_figura(fig, 440)


def composicion_perfiles(asignacion: list[dict[str, Any]], claves: list[str]) -> go.Figure:
    """Fracción de ventanas de 3 años en cada perfil, por instrumento (barras apiladas)."""
    df = pd.DataFrame(asignacion)
    fig = go.Figure()
    if df.empty or "instrumento" not in df:
        return estilo_figura(fig, 300)
    df = df[df["instrumento"].isin(claves)]
    for perfil in perfiles_asignacion(asignacion):
        col = f"prop_{perfil}"
        if col not in df:
            continue
        color, _, patron = estilo_perfil(perfil)
        fig.add_trace(
            go.Bar(
                y=df["instrumento"],
                x=df[col].fillna(0) * 100,
                orientation="h",
                name=nombre_perfil(perfil),
                marker=dict(color=color, pattern_shape=patron),
                hovertemplate=t("graf.hover_ventanas")
                + "<extra>"
                + perfil_texto(perfil)
                + "</extra>",
            )
        )
    fig.update_xaxes(title=t("graf.ventanas"), ticksuffix="%", range=[0, 100])
    fig = estilo_figura(fig, max(260, 50 * len(df) + 140))
    fig.update_layout(
        barmode="stack",
        hovermode="closest",
        margin=dict(t=60),
        legend=dict(y=1.02, yanchor="bottom", x=0, traceorder="normal"),
    )
    return fig


def poder_compra(df: pd.DataFrame, monto: float) -> go.Figure:
    """Poder de compra del ahorro sin rendimiento vs reinvertido en CETES (en pesos de hoy)."""
    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=df["fecha"],
            y=df["colchon_real"],
            mode="lines",
            line=dict(color=COLORES["baja"], width=2.5),
            name=t("graf.guardado"),
            hovertemplate="%{y:$,.0f}",
        )
    )
    fig.add_trace(
        go.Scatter(
            x=df["fecha"],
            y=df["cetes_real"],
            mode="lines",
            line=dict(color=COLORES["sube"], width=2.5, dash="dash"),
            name=t("graf.reinvertido"),
            hovertemplate="%{y:$,.0f}",
        )
    )
    fig.add_hline(
        y=monto,
        line=dict(color=COLORES["tenue"], dash="dot"),
        annotation_text=t("graf.poder_inicial"),
        annotation_position="bottom right",
        annotation_font_color=COLORES["tenue"],
    )
    fig.update_yaxes(title=t("graf.poder_eje"), tickprefix="$", tickformat=",.0f")
    fig.update_xaxes(hoverformat=formato_fecha_plotly(), tickformat="%Y")
    fig = estilo_figura(fig, 400)
    fig.update_layout(margin=dict(r=48))  # la etiqueta de la línea base no se recorta
    return fig


def inflacion_vs_cetes(historia: list[dict[str, Any]]) -> go.Figure:
    """Inflación anual vs tasa de CETES 28 (mensual)."""
    df = pd.DataFrame(historia)
    fig = go.Figure()
    if df.empty:
        return estilo_figura(fig, 360)
    df["fecha"] = pd.to_datetime(df["fecha"])
    if "inflacion_anual" in df:
        fig.add_trace(
            go.Scatter(
                x=df["fecha"],
                y=df["inflacion_anual"] * 100,
                mode="lines",
                line=dict(color=COLORES["aviso"], width=2.2),
                name=t("graf.inflacion_anual"),
                hovertemplate="%{y:.2f}%",
                connectgaps=True,
            )
        )
    if "cetes28" in df:
        fig.add_trace(
            go.Scatter(
                x=df["fecha"],
                y=df["cetes28"],
                mode="lines",
                line=dict(color=COLORES["info"], width=2.2, dash="dash"),
                name=t("graf.cetes_anual"),
                hovertemplate="%{y:.2f}%",
                connectgaps=True,
            )
        )
    fig.update_yaxes(title=t("graf.pct_anual"), ticksuffix="%")
    fig.update_xaxes(hoverformat=formato_fecha_plotly(), tickformat="%Y")
    return estilo_figura(fig, 360)


def barras_modelo_baseline(
    mod: dict[str, Any], base: dict[str, Any], claves: dict[str, str], titulo_y: str
) -> go.Figure:
    """Barras agrupadas modelo vs baseline para un conjunto de métricas."""
    fig = go.Figure()
    etiquetas = list(claves.values())
    for nombre, datos, color, patron in (
        (t("graf.modelo"), mod, _color_modelo(), ""),
        (t("graf.baseline"), base, _color_baseline(), "/"),
    ):
        valores = [datos.get(k) for k in claves]
        fig.add_trace(
            go.Bar(
                x=etiquetas,
                y=valores,
                name=nombre,
                marker=dict(color=color, pattern_shape=patron),
                text=[f"{v:.4f}" if v is not None else "—" for v in valores],
                textposition="outside",
                textfont=dict(color=COLORES["texto"]),
            )
        )
    fig.update_layout(barmode="group", hovermode="closest")
    fig.update_yaxes(title=titulo_y)
    return estilo_figura(fig, 360)


def cobertura(mod: dict[str, Any], base: dict[str, Any]) -> go.Figure:
    """Cobertura real del intervalo P10–P90 vs el 80 % nominal."""
    fig = go.Figure()
    nombres = [t("graf.modelo"), t("graf.baseline")]
    valores = [mod.get("cobertura_p10_p90"), base.get("cobertura_p10_p90")]
    fig.add_trace(
        go.Bar(
            x=nombres,
            y=[(v or 0) * 100 for v in valores],
            marker=dict(color=[_color_modelo(), _color_baseline()], pattern_shape=["", "/"]),
            text=[f"{(v or 0):.1%}" for v in valores],
            textposition="outside",
            textfont=dict(color=COLORES["texto"]),
            showlegend=False,
        )
    )
    fig.add_hline(
        y=COBERTURA_NOMINAL * 100,
        line=dict(color=COLORES["aviso"], dash="dash"),
        annotation_text=t("graf.objetivo80"),
        annotation_position="bottom left",
        annotation_font_color=COLORES["aviso"],
    )
    fig.update_yaxes(title=t("graf.casos"), ticksuffix="%", range=[0, 105])
    fig.update_layout(hovermode="closest")
    return estilo_figura(fig, 360)


def shap_barras(shap_top: list[dict[str, Any]], n: int) -> go.Figure:
    """Importancia SHAP global (media |SHAP|) de las n variables más influyentes."""
    df = pd.DataFrame(shap_top).head(n)
    fig = go.Figure()
    if df.empty:
        return estilo_figura(fig, 300)
    df = df.iloc[::-1]
    fig.add_trace(
        go.Bar(
            y=df["variable"],
            x=df["mean_abs_shap"],
            orientation="h",
            marker=dict(color=COLORES["acento"]),
            text=[f"{p:.0%}" for p in df.get("proporcion", [0] * len(df))],
            textposition="outside",
            textfont=dict(color=COLORES["texto"]),
            cliponaxis=False,
            hovertemplate="%{y}: %{x:.4f}<extra></extra>",
            showlegend=False,
        )
    )
    fig.update_xaxes(title=t("graf.shap_eje"))
    fig.update_layout(hovermode="closest")
    return estilo_figura(fig, max(300, 28 * len(df) + 100))


def kmeans_metricas(
    df: pd.DataFrame, k_elegido: int | None, k_optimo: int | None = None
) -> go.Figure:
    """Codo (inercia), Silueta y Davies-Bouldin por k, con el k elegido (★) marcado.

    Si `k_optimo` difiere del elegido (k fijado por interpretabilidad), se marca con ◇.
    """
    fig = make_subplots(
        rows=1,
        cols=3,
        subplot_titles=(t("graf.codo"), t("graf.silueta"), t("graf.db")),
        horizontal_spacing=0.08,
    )
    for i, (col, color) in enumerate(
        (
            ("inercia", COLORES["acento"]),
            ("silueta", COLORES["info"]),
            ("davies_bouldin", COLORES["aviso"]),
        ),
        start=1,
    ):
        if col not in df:
            continue
        fig.add_trace(
            go.Scatter(
                x=df["k"],
                y=df[col],
                mode="lines+markers",
                line=dict(color=color, width=2),
                marker=dict(size=8),
                name=col,
                showlegend=False,
                hovertemplate="k=%{x}: %{y:.3f}<extra></extra>",
            ),
            row=1,
            col=i,
        )
        if k_elegido is not None and k_elegido in set(df["k"]):
            fila = df[df["k"] == k_elegido].iloc[0]
            fig.add_trace(
                go.Scatter(
                    x=[k_elegido],
                    y=[fila[col]],
                    mode="markers",
                    marker=dict(size=16, symbol="star", color=COLORES["texto"]),
                    name=t("graf.k_elegido", k=k_elegido),
                    showlegend=False,
                    hoverinfo="skip",
                ),
                row=1,
                col=i,
            )
        if k_optimo is not None and k_optimo != k_elegido and k_optimo in set(df["k"]):
            fila = df[df["k"] == k_optimo].iloc[0]
            fig.add_trace(
                go.Scatter(
                    x=[k_optimo],
                    y=[fila[col]],
                    mode="markers",
                    marker=dict(
                        size=15,
                        symbol="diamond-open",
                        color=COLORES["aviso"],
                        line=dict(width=2),
                    ),
                    name=t("graf.k_optimo", k=k_optimo),
                    showlegend=False,
                    hoverinfo="skip",
                ),
                row=1,
                col=i,
            )
    fig.update_xaxes(dtick=1, title="k")
    fig = estilo_figura(fig, 340)
    fig.update_layout(hovermode="closest", margin=dict(t=50))
    fig.update_annotations(font=dict(color=COLORES["texto"], size=12))
    return fig
