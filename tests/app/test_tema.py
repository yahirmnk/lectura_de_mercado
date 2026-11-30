"""Pruebas del tema: contraste WCAG de la paleta, modo claro/oscuro, emojis y Plotly."""

import re
from pathlib import Path

import pytest

from app.components import graficas as g
from app.components.theme import (
    COLORES,
    PALETAS,
    PERFILES_POR_TEMA,
    con_tema,
    config_plotly,
    contraste,
    css_variables,
)
from app.i18n import con_idioma
from tests.app.conftest import simulacion

APP = Path(__file__).resolve().parents[2] / "app"

# Rangos de emoji (pictogramas, símbolos y dingbats, banderas, selectores de variación, ZWJ).
EMOJI = re.compile(
    "["
    "\U0001f000-\U0001faff"
    "\U00002600-\U000027bf"
    "\U00002b00-\U00002bff"
    "\U00002300-\U000023ff"
    "\U0000fe0f\U0000200d\U000020e3"
    "\U000024c2\U00003030\U0000303d\U00003297\U00003299"
    "\U00002194-\U00002199\U000021a9-\U000021aa"
    "\U000025aa-\U000025ab\U000025b6\U000025c0\U000025fb-\U000025fe"
    "\U00002934-\U00002935\U00002122\U00002139"
    "]"
)
# Símbolos tipográficos de datos permitidos (no son emoji en este contexto).
PERMITIDOS = set("▲▼●■◆★◇")

TEXTO_NORMAL = 4.5
TEXTO_GRANDE = 3.0


@pytest.mark.parametrize("modo", ["oscuro", "claro"])
@pytest.mark.parametrize("fondo", ["fondo", "panel"])
def test_contraste_texto_normal_aa(modo: str, fondo: str) -> None:
    p = PALETAS[modo]
    for clave in ("texto", "tenue", "sube", "baja", "acento", "info", "aviso"):
        ratio = contraste(p[clave], p[fondo])
        assert ratio >= TEXTO_NORMAL, f"{modo}: {clave} sobre {fondo} = {ratio:.2f}"


@pytest.mark.parametrize("modo", ["oscuro", "claro"])
def test_contraste_marca_botones_y_graficas(modo: str) -> None:
    p = PALETAS[modo]
    # Logotipo (texto grande y en negritas): ≥ 3:1.
    assert contraste(p["marca"], p["fondo"]) >= TEXTO_GRANDE
    # Texto del botón primario sobre el morado.
    assert contraste(p["sobre_primario"], p["primario"]) >= TEXTO_NORMAL
    # Elementos gráficos (perfiles K-Means) sobre el panel: ≥ 3:1.
    for perfil, color in PERFILES_POR_TEMA[modo].items():
        assert contraste(color, p["panel"]) >= TEXTO_GRANDE, f"{modo}: {perfil}"


def test_rojo_de_marca_distinto_del_rojo_de_perdida() -> None:
    for p in PALETAS.values():
        assert p["marca"].upper() != p["baja"].upper()

        # Tono distinto: la marca tira a carmesí-magenta y la pérdida a rojo-coral.
        def tono(h: str) -> float:
            r, gg, b = (int(h.lstrip("#")[i : i + 2], 16) / 255 for i in (0, 2, 4))
            import colorsys

            return colorsys.rgb_to_hsv(r, gg, b)[0] * 360

        assert tono(p["marca"]) > 320 and tono(p["baja"]) < 20


def test_colores_siguen_al_modo_activo() -> None:
    with con_tema("claro"):
        assert COLORES["fondo"] == PALETAS["claro"]["fondo"]
        assert "--pa-df-filter:invert(1)" in css_variables().replace(" ", "")[:2000]
        fig = g.abanico(simulacion(1000, 3, "SPY"), 0.04)
        assert fig.layout.font.color == PALETAS["claro"]["texto"]
        assert fig.layout.template.layout.paper_bgcolor is not None
    assert COLORES["fondo"] == PALETAS["oscuro"]["fondo"]
    fig = g.abanico(simulacion(1000, 3, "SPY"), 0.04)
    assert fig.layout.font.color == PALETAS["oscuro"]["texto"]
    assert fig.layout.paper_bgcolor == "rgba(0,0,0,0)"
    assert fig.layout.separators == ".,"


def test_config_plotly_por_idioma() -> None:
    assert config_plotly()["locale"] == "es-mx"
    assert config_plotly()["locales"]["es-mx"]["format"]["shortMonths"][10] == "nov"
    with con_idioma("en"):
        assert "locale" not in config_plotly()


def test_sin_emojis_en_la_interfaz() -> None:
    hallazgos = []
    for archivo in sorted(APP.rglob("*")):
        if archivo.suffix not in (".py", ".css", ".toml") or "__pycache__" in archivo.parts:
            continue
        for n, linea in enumerate(archivo.read_text(encoding="utf-8").splitlines(), 1):
            for caracter in EMOJI.findall(linea):
                if caracter not in PERMITIDOS:
                    hallazgos.append(f"{archivo.relative_to(APP)}:{n}: {caracter!r}")
    config = APP.parent / ".streamlit" / "config.toml"
    hallazgos += [f"config.toml: {c!r}" for c in EMOJI.findall(config.read_text("utf-8"))]
    assert not hallazgos, hallazgos


def test_el_detector_de_emojis_funciona() -> None:
    assert EMOJI.findall("📈 ⚠ ✦ ▶ 💬")
    assert not [c for c in EMOJI.findall("▲ ▼ ● ■ ◆ ★ ◇ → ↻ ·") if c not in PERMITIDOS]
