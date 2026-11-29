"""Orquestador del ETL de ProyectaIA.

Uso: `uv run python -m etl.pipeline`

Extrae (yfinance, Banxico SIE, FRED) -> guarda crudos -> limpia -> construye variables
sin look-ahead y targets futuros -> guarda procesados -> (opcional) sube a S3.
Si una fuente falla se registra en el resumen y el resto del pipeline continúa.
"""

import logging
from collections.abc import Callable
from datetime import date
from pathlib import Path

import pandas as pd

from core.config import Settings, get_settings
from etl.clean import clean_banxico, clean_fred, clean_market
from etl.extract import extract_banxico, extract_fred, extract_yfinance
from etl.features import (
    add_cross_index_features,
    build_features,
    build_macro_disponible,
    columnas_explicativas,
    pares_cruzados,
)
from etl.load import load_parquet, load_to_s3, nombre_archivo

logger = logging.getLogger("etl.pipeline")


def _fila_resumen(
    fuente: str, serie: str, nombre: str, datos: pd.DataFrame | pd.Series | None, reporte: dict
) -> dict:
    """Construye una fila del resumen por serie."""
    vacio = datos is None or len(datos) == 0
    return {
        "fuente": fuente,
        "serie": serie,
        "nombre": nombre,
        "registros": 0 if vacio else len(datos),
        "fecha_min": None if vacio else datos.index.min().date(),
        "fecha_max": None if vacio else datos.index.max().date(),
        "nulos_antes": reporte.get("nulos_antes"),
        "nulos_despues": reporte.get("nulos_despues"),
        "duplicados": reporte.get("duplicados"),
        "descartadas": reporte.get("filas_descartadas"),
        "sin_operacion": reporte.get("sin_operacion"),
        "estado": reporte.get("estado", "ok"),
        "error": reporte.get("error", ""),
    }


def _sanitizar(mensaje: str, secretos: list[str]) -> str:
    """Oculta tokens/llaves que pudieran aparecer en un mensaje de error."""
    for secreto in secretos:
        if secreto:
            mensaje = mensaje.replace(secreto, "***")
    return mensaje


def _procesar_serie(
    fuente: str,
    serie: str,
    nombre: str,
    extraer: Callable[[], pd.DataFrame],
    limpiar: Callable[[pd.DataFrame], tuple],
    dirs: dict[str, Path],
    secretos: list[str] | None = None,
) -> tuple[pd.DataFrame | pd.Series | None, dict]:
    """Extrae, guarda crudo, limpia y guarda limpio una serie; captura errores."""
    try:
        crudo = extraer()
        load_parquet(crudo, dirs["raw"] / fuente / f"{nombre_archivo(serie)}.parquet")
        limpio, reporte = limpiar(crudo)
        if reporte.get("sin_operacion"):
            logger.info(
                "%s: %d días sin operación (volumen 0) descartados: %s",
                serie,
                reporte["sin_operacion"],
                ", ".join(reporte.get("fechas_sin_operacion", [])),
            )
        load_parquet(limpio, dirs["processed"] / "series" / f"{nombre_archivo(nombre)}.parquet")
        return limpio, _fila_resumen(fuente, serie, nombre, limpio, reporte)
    except Exception as error:  # noqa: BLE001 - una fuente caída no detiene el pipeline
        mensaje = _sanitizar(f"{type(error).__name__}: {error}", secretos or [])
        logger.error("Fuente %s/%s falló: %s", fuente, serie, mensaje)
        fila = _fila_resumen(fuente, serie, nombre, None, {"estado": "error", "error": mensaje})
        return None, fila


def resumen_features(
    tablas: dict[str, pd.DataFrame], settings: Settings | None = None
) -> pd.DataFrame:
    """Resumen de la tabla de variables por instrumento (nulos por calentamiento, etc.).

    Incluye tipo de instrumento, moneda y número de rendimientos diarios marcados como
    atípicos (`outlier_ret_1d`).
    """
    settings = settings or get_settings()
    filas = []
    for ticker, df in tablas.items():
        x = df[columnas_explicativas(df)]
        targets = df[[c for c in df.columns if c.startswith("target_")]]
        filas.append(
            {
                "ticker": ticker,
                "tipo": settings.tipo_ticker(ticker),
                "moneda": settings.moneda_ticker(ticker),
                "filas": len(df),
                "fecha_min": df.index.min().date(),
                "fecha_max": df.index.max().date(),
                "filas_X_completas": int(x.notna().all(axis=1).sum()),
                "filas_con_target_12m": int(df["target_ret_12m"].notna().sum())
                if "target_ret_12m" in df
                else 0,
                "nulos_X": int(x.isna().sum().sum()),
                "nulos_targets": int(targets.isna().sum().sum()),
                "atipicos_ret_1d": int(df["outlier_ret_1d"].sum()) if "outlier_ret_1d" in df else 0,
            }
        )
    return pd.DataFrame(filas)


def run_pipeline(settings: Settings | None = None) -> dict[str, pd.DataFrame]:
    """Corre el ETL completo y devuelve {'series': resumen, 'features': resumen}."""
    settings = settings or get_settings()
    base = Path(settings.data_dir)
    dirs = {"raw": base / "raw", "processed": base / "processed"}
    filas: list[dict] = []
    secretos = [settings.banxico_token, settings.fred_api_key]

    # 1) Mercado (índices/ETFs, acciones y VIX). A las acciones se les quitan los días
    # sin operación (volumen 0), ver `clean_market`.
    precios: dict[str, pd.DataFrame] = {}
    for ticker in [*settings.etl_tickers_features, settings.yf_vix_ticker]:
        es_accion = settings.tipo_ticker(ticker) == "accion"
        limpio, fila = _procesar_serie(
            "yfinance",
            ticker,
            ticker,
            lambda t=ticker: extract_yfinance(t, settings),
            lambda crudo, a=es_accion: clean_market(crudo, descartar_volumen_cero=a),
            dirs,
            secretos,
        )
        filas.append(fila)
        if limpio is not None:
            precios[ticker] = limpio

    # 2) Macro México y EE. UU.
    macro: dict[str, pd.Series] = {}
    for serie_id, nombre in settings.banxico_series.items():
        limpio, fila = _procesar_serie(
            "banxico",
            serie_id,
            nombre,
            lambda s=serie_id: extract_banxico(s, settings),
            lambda crudo, n=nombre: clean_banxico(crudo, n),
            dirs,
            secretos,
        )
        filas.append(fila)
        if limpio is not None:
            macro[nombre] = limpio
    for serie_id, nombre in settings.fred_series.items():
        limpio, fila = _procesar_serie(
            "fred",
            serie_id,
            nombre,
            lambda s=serie_id: extract_fred(s, settings),
            lambda crudo, n=nombre: clean_fred(crudo, n),
            dirs,
            secretos,
        )
        filas.append(fila)
        if limpio is not None:
            macro[nombre] = limpio

    # 3) Variables por instrumento
    vix = precios.get(settings.yf_vix_ticker)
    macro_disp = build_macro_disponible(macro, None if vix is None else vix["close"], settings)
    load_parquet(macro_disp, dirs["processed"] / "macro_disponible.parquet")
    tablas: dict[str, pd.DataFrame] = {}
    for ticker in settings.etl_tickers_features:
        if ticker not in precios:
            continue
        # Macro as-of hacia atrás sobre el calendario propio (BMV para WALMEX.MX).
        tablas[ticker] = build_features(precios[ticker], macro_disp, settings, ticker=ticker)
    # Variables relativas (correlación/beta móviles, momentum relativo): índices entre sí
    # y acciones contra su referencia de mercado (^GSPC).
    tablas = add_cross_index_features(tablas, pares_cruzados(settings))
    for ticker, tabla in tablas.items():
        load_parquet(tabla, dirs["processed"] / "features" / f"{nombre_archivo(ticker)}.parquet")
    if tablas:
        load_parquet(pd.concat(tablas.values()), dirs["processed"] / "features_all.parquet")

    resumen_series = pd.DataFrame(filas)
    resumen_feat = resumen_features(tablas, settings)
    dirs["processed"].mkdir(parents=True, exist_ok=True)
    resumen_series.to_csv(dirs["processed"] / "etl_resumen.csv", index=False)
    resumen_feat.to_csv(dirs["processed"] / "etl_resumen_features.csv", index=False)

    # 4) S3 (desactivado por defecto)
    fecha = date.today().isoformat()
    for fuente in ("yfinance", "banxico", "fred"):
        if (dirs["raw"] / fuente).exists():
            load_to_s3(dirs["raw"] / fuente, f"raw/{fuente}/{fecha}", settings)
    load_to_s3(dirs["processed"], f"processed/{fecha}", settings)

    return {"series": resumen_series, "features": resumen_feat}


def main() -> None:
    """Punto de entrada de línea de comandos: corre el ETL e imprime el resumen."""
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    resultado = run_pipeline()
    with pd.option_context("display.width", 200, "display.max_columns", 20):
        print("\n=== Resumen por serie ===")
        print(resultado["series"].drop(columns="error").to_string(index=False))
        errores = resultado["series"][resultado["series"]["estado"] == "error"]
        for _, fila in errores.iterrows():
            print(f"ERROR {fila['fuente']}/{fila['serie']}: {fila['error']}")
        print("\n=== Resumen de variables por instrumento ===")
        print(resultado["features"].to_string(index=False))


if __name__ == "__main__":
    main()
