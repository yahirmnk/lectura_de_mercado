"""Pruebas del módulo de traducciones (app/i18n.py) y del formato por idioma."""

import ast
import re
from pathlib import Path

import pytest

from app import i18n
from app.components import formato as f
from app.i18n import TEXTOS, con_idioma, nombre_instrumento, t, traducir_api

APP = Path(__file__).resolve().parents[2] / "app"


def test_todas_las_claves_tienen_es_y_en() -> None:
    for clave, par in TEXTOS.items():
        assert isinstance(par, tuple) and len(par) == 2, clave
        es, en = par
        assert es.strip() and en.strip(), clave


def test_mismos_marcadores_en_ambos_idiomas() -> None:
    marcador = re.compile(r"(?<!\{)\{([a-z_]+)[^{}]*\}(?!\})")
    for clave, (es, en) in TEXTOS.items():
        assert set(marcador.findall(es)) == set(marcador.findall(en)), clave


def test_t_usa_el_idioma_activo() -> None:
    assert t("comun.aviso_legal") == "Herramienta educativa. No constituye asesoría financiera."
    with con_idioma("en"):
        assert t("comun.aviso_legal") == "Educational tool. Not financial advice."
        assert t("unidad.anios", n=3) == "3 years"
    assert t("unidad.anios", n=3) == "3 años"
    assert t("clave.inexistente") == "clave.inexistente"


def _claves_usadas() -> set[str]:
    """Claves literales usadas en `t("…")` dentro de app/ (sin las construidas con f-strings)."""
    claves: set[str] = set()
    for archivo in APP.rglob("*.py"):
        arbol = ast.parse(archivo.read_text(encoding="utf-8"))
        for nodo in ast.walk(arbol):
            if (
                isinstance(nodo, ast.Call)
                and isinstance(nodo.func, ast.Name)
                and nodo.func.id == "t"
                and nodo.args
                and isinstance(nodo.args[0], ast.Constant)
                and isinstance(nodo.args[0].value, str)
            ):
                claves.add(nodo.args[0].value)
    return claves


def test_toda_clave_usada_existe() -> None:
    faltantes = sorted(c for c in _claves_usadas() if c not in TEXTOS)
    assert not faltantes, faltantes


def test_notas_fijas_de_la_api_coinciden_con_el_backend() -> None:
    from api.services.explicacion import NOTAS_EN
    from ml import montecarlo as mc

    for nombre in (
        "NOTA_MONEDA_MERCADO",
        "NOTA_MONEDA_CETES",
        "NOTA_MONEDA_ACCION_USD",
        "NOTA_MONEDA_ACCION_MXN",
        "NOTA_SESGO_ACCION",
    ):
        es = getattr(mc, nombre)
        assert getattr(i18n, nombre) == es, nombre
        assert i18n.NOTAS_API_EN[es] == NOTAS_EN[es], nombre


def test_traducir_api_y_nombres() -> None:
    assert traducir_api(i18n.NOTA_MONEDA_CETES) == i18n.NOTA_MONEDA_CETES
    assert traducir_api("Texto libre") == "Texto libre"
    with con_idioma("en"):
        assert traducir_api(i18n.NOTA_MONEDA_CETES).startswith("The projection is in Mexican")
        assert traducir_api("Texto libre") == "Texto libre"
        assert nombre_instrumento("CETES a 28 días") == "28-day CETES"
    assert nombre_instrumento("CETES a 28 días") == "CETES a 28 días"


@pytest.mark.parametrize(
    ("idioma", "fecha", "mes"),
    [("es", "27 nov 2026", "nov 2026"), ("en", "Nov 27, 2026", "Nov 2026")],
)
def test_fechas_por_idioma(idioma: str, fecha: str, mes: str) -> None:
    with con_idioma(idioma):
        assert f.fecha_texto("2026-11-27") == fecha
        assert f.mes_anio("2026-11-27") == mes
        assert f.fecha_texto(None) == "—"
        assert f.fecha_texto("sin fecha") == "sin fecha"


def test_numeros_y_textos_en_ingles() -> None:
    with con_idioma("en"):
        assert f.dinero(12345.67, "MXN", 2) == "$12,345.67 MXN"
        assert f.pct_flecha(0.034) == "▲ +3.4%"
        assert f.plazo_texto(1) == "1 year" and f.meses_texto(3) == "3 months"
        assert f.nombre_perfil("moderado-conservador") == "Moderate-conservative"
        assert f.nombre_tipo("accion") == "Single stock"
        assert f.mejor_en("pinball_q90", 0.0118, 0.0121) == "▲ Model"
        assert f.eje_tiempo({"plazo_anios": 5}) == (1.0, "Years")
        assert f.texto_sesgo({}).startswith("Single stock")
    assert f.dinero(12345.67, "MXN", 2) == "$12,345.67 MXN"
