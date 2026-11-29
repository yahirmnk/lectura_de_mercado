"""Schemas de /mercado/resumen."""

from pydantic import BaseModel, ConfigDict, Field

from api.schemas.comun import AVISO


class IndicadoresOut(BaseModel):
    """Indicadores macro de México vigentes (último dato disponible)."""

    inflacion_anual: float | None = Field(
        None, description="Inflación anual del INPC (fracción, 0.037 = 3.7 %).", examples=[0.0375]
    )
    inflacion_fecha: str | None = Field(None, description="Mes del último INPC publicado.")
    cetes28: float | None = Field(None, description="Tasa de CETES 28 días (% anual).")
    cetes28_fecha: str | None = Field(None, description="Fecha de la última subasta.")
    tasa_real: float | None = Field(
        None, description="Tasa real de CETES 28: (1 + CETES) / (1 + inflación) - 1 (fracción)."
    )
    tasa_objetivo: float | None = Field(None, description="Tasa objetivo de Banxico (% anual).")
    tipo_cambio: float | None = Field(None, description="Tipo de cambio FIX (MXN por USD).")
    tipo_cambio_cambio_1d: float | None = Field(None, description="Cambio diario del FIX.")
    vix: float | None = Field(None, description="Índice de volatilidad del mercado de EUA.")


class CotizacionOut(BaseModel):
    """Último cierre de un instrumento o serie de mercado."""

    clave: str = Field(..., examples=["^GSPC"])
    etiqueta: str = Field(..., description="Texto corto para el ticker.", examples=["S&P500"])
    ultimo: float = Field(..., description="Último cierre.")
    fecha: str = Field(..., description="Fecha del último cierre.")
    cambio_1d: float | None = Field(None, description="Cambio vs el cierre anterior (fracción).")
    rendimiento_12m: float | None = Field(
        None, description="Cambio de precio en los últimos 12 meses (fracción)."
    )


class PuntoHistoriaOut(BaseModel):
    """Dato mensual para las gráficas históricas del Inicio."""

    fecha: str = Field(..., description="Mes (AAAA-MM-01).")
    inpc: float | None = Field(None, description="Índice Nacional de Precios al Consumidor.")
    inflacion_anual: float | None = Field(None, description="Inflación anual (fracción).")
    cetes28: float | None = Field(None, description="Tasa promedio de CETES 28 del mes (%).")


class MercadoOut(BaseModel):
    """Resumen de mercado: indicadores, cotizaciones e historia mensual."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "fecha_datos": "2026-11-27",
                    "indicadores": {
                        "inflacion_anual": 0.0375,
                        "inflacion_fecha": "2026-10-01",
                        "cetes28": 6.2,
                        "cetes28_fecha": "2026-11-26",
                        "tasa_real": 0.0237,
                        "tasa_objetivo": 6.25,
                        "tipo_cambio": 19.66,
                        "tipo_cambio_cambio_1d": -0.003,
                        "vix": 23.8,
                    },
                    "cotizaciones": [
                        {
                            "clave": "^GSPC",
                            "etiqueta": "S&P500",
                            "ultimo": 7297.49,
                            "fecha": "2026-11-27",
                            "cambio_1d": 0.016,
                            "rendimiento_12m": 0.09,
                        }
                    ],
                    "historia": [
                        {
                            "fecha": "2026-10-01",
                            "inpc": 147.026,
                            "inflacion_anual": 0.0375,
                            "cetes28": 6.2,
                        }
                    ],
                    "fuente": "Banxico (SIE) y cierres de mercado procesados por el ETL",
                    "aviso": AVISO,
                }
            ]
        }
    )

    fecha_datos: str | None = Field(None, description="Fecha más reciente entre las series.")
    indicadores: IndicadoresOut
    cotizaciones: list[CotizacionOut] = Field([], description="Cierres para el ticker.")
    historia: list[PuntoHistoriaOut] = Field([], description="Serie mensual desde `desde`.")
    fuente: str = Field(..., description="Origen de los datos.")
    aviso: str = Field(AVISO)
