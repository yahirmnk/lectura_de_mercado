"""Pruebas de parseo y extracción de Banxico (sin red)."""

import pandas as pd
import pytest

from etl.clean import clean_banxico, parse_numero_banxico
from etl.extract import ConfigFaltanteError, _rangos_por_anios, extract_banxico, parse_banxico_json

PAYLOAD = {
    "bmx": {
        "series": [
            {
                "idSerie": "SF43718",
                "titulo": "Tipo de cambio FIX",
                "datos": [
                    {"fecha": "02/01/2020", "dato": "18.8817"},
                    {"fecha": "03/01/2020", "dato": "N/E"},
                    {"fecha": "13/01/2020", "dato": "1,234.50"},
                    {"fecha": "13/01/2020", "dato": "18.90"},
                ],
            }
        ]
    }
}


def test_parse_json_conserva_texto_crudo() -> None:
    df = parse_banxico_json(PAYLOAD)
    assert list(df.columns) == ["serie", "fecha", "dato"]
    assert len(df) == 4
    assert df.loc[1, "dato"] == "N/E"


def test_parse_json_vacio() -> None:
    assert parse_banxico_json({}).empty


def test_parse_numero_ne_y_comas() -> None:
    valores = parse_numero_banxico(pd.Series(["N/E", "1,234.50", " 7.25 ", ""]))
    assert pd.isna(valores[0]) and pd.isna(valores[3])
    assert valores[1] == pytest.approx(1234.50)
    assert valores[2] == pytest.approx(7.25)


def test_clean_banxico_fechas_ddmmyyyy_y_duplicados() -> None:
    serie, reporte = clean_banxico(parse_banxico_json(PAYLOAD), "tipo_cambio_fix")
    # 13/01/2020 es 13 de enero (dd/mm), no se confunde con un mes 13.
    assert serie.index.tolist() == [pd.Timestamp("2020-01-02"), pd.Timestamp("2020-01-13")]
    assert serie.loc["2020-01-13"] == pytest.approx(18.90)  # duplicado: se queda el último
    assert reporte["nulos_antes"] == 1
    assert reporte["nulos_despues"] == 0
    assert reporte["duplicados"] == 1


def test_clean_banxico_fuera_de_rango() -> None:
    crudo = pd.DataFrame({"fecha": ["01/02/2020", "02/02/2020"], "dato": ["7.0", "-50"]})
    serie, reporte = clean_banxico(crudo, "cetes28")
    assert len(serie) == 1 and reporte["fuera_de_rango"] == 1


def test_sin_token_falla_con_mensaje_claro(settings) -> None:
    with pytest.raises(ConfigFaltanteError, match="BANXICO_TOKEN"):
        extract_banxico("SF43718", settings)


def test_extract_banxico_con_sesion_simulada(settings, monkeypatch) -> None:
    settings.banxico_token = "token-prueba"
    settings.etl_start_date = "2019-01-01"
    urls: list[str] = []

    class Respuesta:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict:
            return PAYLOAD

    class Sesion:
        def __init__(self) -> None:
            self.headers: dict = {}

        def get(self, url: str, timeout: int) -> Respuesta:
            urls.append(url)
            return Respuesta()

    monkeypatch.setattr("etl.extract.crear_sesion", lambda *a, **k: Sesion())
    df = extract_banxico("SF43718", settings, fin=pd.Timestamp("2020-06-30").date())
    assert len(urls) == 1
    assert urls[0].endswith("/series/SF43718/datos/2019-01-01/2020-06-30")
    assert len(df) == 4


def test_rangos_por_anios_cubren_todo_sin_huecos() -> None:
    inicio, fin = pd.Timestamp("1985-01-01").date(), pd.Timestamp("2026-11-28").date()
    rangos = _rangos_por_anios(inicio, fin, 10)
    assert rangos[0][0] == inicio and rangos[-1][1] == fin
    for (_, hasta), (desde, _) in zip(rangos, rangos[1:], strict=False):
        assert (pd.Timestamp(desde) - pd.Timestamp(hasta)).days == 1
