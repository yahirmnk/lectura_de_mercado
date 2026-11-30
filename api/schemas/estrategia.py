"""Schemas de /estrategia/backtest (backtest histórico de la señal P10, Mejora 3)."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from api.schemas.comun import AVISO

Moneda = Literal["MXN", "USD"]


class MetricasSerie(BaseModel):
    """Métricas de una serie (estrategia, comprar y mantener o CETES) en un periodo."""

    n_meses: int | None = Field(None, description="Meses evaluados.")
    rendimiento_anualizado: float | None = Field(None, description="Fracción anual (0.17 = 17%).")
    volatilidad_anualizada: float | None = Field(None, description="Desviación estándar anual.")
    sharpe: float | None = Field(
        None, description="Exceso mensual sobre CETES anualizado; null para la serie CETES."
    )
    caida_maxima: float | None = Field(None, description="Máxima caída desde un pico (negativa).")
    operaciones: int | None = Field(None, description="Cambios índice <-> CETES (entrada incl.).")
    operaciones_por_anio: float | None = None
    pct_meses_invertido: float | None = Field(None, description="Fracción de meses en el índice.")
    rendimiento_acumulado: float | None = Field(None, description="Fracción acumulada del periodo.")


class MetricasPeriodo(BaseModel):
    """Métricas de un periodo (validación o test) en la moneda pedida."""

    inicio: str | None = Field(None, examples=["2022-11-25"])
    fin: str | None = Field(None, examples=["2025-11-25"])
    n_meses: int | None = None
    estrategia: MetricasSerie
    comprar_mantener: MetricasSerie
    cetes: MetricasSerie


class MetricasBacktest(BaseModel):
    """Métricas de validación (2004-12 -> 2022-08) y test (2022-11 -> 2025-11)."""

    validacion: MetricasPeriodo
    test: MetricasPeriodo


class PuntoCurva(BaseModel):
    """Punto mensual de las curvas de capital (base 100)."""

    fecha: str = Field(..., examples=["2022-12-30"])
    estrategia: float | None = None
    comprar_mantener: float | None = None
    cetes: float | None = None
    invertido: bool | None = Field(
        None, description="True si la estrategia estuvo en el índice ese mes (null en el inicio)."
    )


class CurvasBacktest(BaseModel):
    """Curvas de capital por periodo."""

    validacion: list[PuntoCurva] = []
    test: list[PuntoCurva] = []


class EleccionOut(BaseModel):
    """Configuración elegida SOLO con validación para el ticker."""

    horizonte: str = Field(..., examples=["1m"])
    umbral: float = Field(
        ..., description="Se invierte si P10 predicho > umbral.", examples=[-0.13]
    )
    puntaje_validacion: float | None = None
    sharpe_validacion: float | None = None


class FilaRejilla(BaseModel):
    """Candidato (horizonte, umbral) evaluado en validación (Sharpe en MXN)."""

    horizonte: str
    umbral: float
    sharpe: float | None = None
    operaciones: int | None = None
    puntaje: float | None = Field(None, description="Sharpe suavizado menos penalización.")
    sharpe_suavizado: float | None = None
    rendimiento_anualizado: float | None = None


class BacktestOut(BaseModel):
    """Backtest histórico (educativo) de la estrategia P10 vs comprar y mantener y CETES."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "version": "estrategia-v1",
                    "ticker": "^GSPC",
                    "moneda": "MXN",
                    "activos": ["^GSPC", "^IXIC"],
                    "eleccion": {
                        "horizonte": "1m",
                        "umbral": -0.13,
                        "puntaje_validacion": 0.459,
                        "sharpe_validacion": 0.459,
                    },
                    "metricas": {"validacion": "...", "test": "..."},
                    "curvas": {"validacion": [], "test": []},
                    "rejilla_validacion": [
                        {
                            "horizonte": "1m",
                            "umbral": -0.13,
                            "sharpe": 0.459,
                            "operaciones": 3,
                            "puntaje": 0.449,
                        }
                    ],
                    "supuestos": {"senal": "invertido en el índice si P10 > umbral"},
                    "conclusion": "... test: empata en rendimiento y empata en Sharpe ...",
                    "nota_adr008": "ADR-008: ...",
                    "aviso": AVISO,
                }
            ]
        }
    )

    version: str
    ticker: str
    moneda: Moneda
    activos: list[str]
    eleccion: EleccionOut
    metricas: MetricasBacktest
    curvas: CurvasBacktest
    rejilla_validacion: list[FilaRejilla] = Field(
        [],
        description="Rejilla de validación del ticker (la metadata la guarda por ticker; "
        "si viniera como lista se filtra por la columna `ticker` cuando existe).",
    )
    supuestos: dict[str, str] = {}
    conclusion: str = Field(
        description="Conclusión automática en el idioma pedido (vacía si no se pudo armar en "
        "inglés)."
    )
    idioma: Literal["es", "en"] = "es"
    nota_adr008: str | None = None
    aviso: str = AVISO
