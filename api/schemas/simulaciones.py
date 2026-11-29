"""Schemas de /simulaciones."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator

from api.schemas.comun import AVISO
from core.config import get_settings

_S = get_settings()


def instrumentos_validos() -> list[str]:
    """Claves que acepta el simulador (índices, ETFs mapeados a su índice y CETES)."""
    s = get_settings()
    return [*s.ml_train_tickers, *s.ml_etf_index_map, s.cetes_instrument]


class SimulacionIn(BaseModel):
    """Parámetros de la simulación. El usuario es anónimo (sin datos personales)."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {"monto": 10000, "plazo_anios": 3, "instrumento": "SPY"},
                {"monto": 50000, "plazo_anios": 5, "instrumento": "CETES28", "alias": "inv-01"},
            ]
        }
    )

    monto: float = Field(
        ...,
        gt=0,
        le=_S.api_monto_max,
        description="Monto inicial a invertir (USD para índices/ETFs, MXN para CETES).",
        examples=[10000],
    )
    plazo_anios: float = Field(
        ...,
        ge=_S.api_plazo_min_anios,
        le=_S.api_plazo_max_anios,
        description="Plazo en años (admite fracciones, p. ej. 2.5).",
        examples=[3],
    )
    instrumento: str = Field(
        ...,
        description="Clave del instrumento (ver GET /instrumentos): "
        + ", ".join(instrumentos_validos()),
        examples=["SPY"],
    )
    usuario_id: uuid.UUID | None = Field(
        None, description="Id de un usuario anónimo existente (opcional)."
    )
    alias: str | None = Field(
        None,
        min_length=1,
        max_length=40,
        pattern=r"^[A-Za-z0-9_\-\.]+$",
        description="Alias no identificable para crear un usuario anónimo (no uses tu nombre).",
        examples=["inv-01"],
    )

    @field_validator("instrumento")
    @classmethod
    def validar_instrumento(cls, valor: str) -> str:
        """Normaliza a mayúsculas y verifica que el instrumento exista."""
        clave = valor.strip().upper()
        validos = instrumentos_validos()
        if clave not in validos:
            raise ValueError(
                f"Instrumento '{valor}' no disponible. Opciones: {', '.join(validos)}."
            )
        return clave


class TrayectoriasOut(BaseModel):
    """Percentiles del valor por año y trayectorias de muestra (para graficar)."""

    t: list[float] = Field(..., description="Tiempos en años (0, 1, 2, ...).")
    p10: list[float] = Field(..., description="Percentil 10 del valor en cada t.")
    p50: list[float] = Field(..., description="Mediana del valor en cada t.")
    p90: list[float] = Field(..., description="Percentil 90 del valor en cada t.")
    media: list[float] = Field(..., description="Valor medio en cada t.")
    muestras: list[list[float]] = Field(..., description="Algunas trayectorias simuladas.")


class SimulacionOut(BaseModel):
    """Resultado de la simulación de Monte Carlo (escenarios, no una cifra exacta)."""

    id: uuid.UUID = Field(..., description="Id de la simulación guardada.")
    usuario_id: uuid.UUID | None = Field(None, description="Usuario anónimo asociado.")
    instrumento: str = Field(..., examples=["SPY"])
    indice: str | None = Field(None, description="Índice usado por el modelo.")
    monto: float = Field(..., examples=[10000])
    plazo_anios: float = Field(..., examples=[3])
    p10: float = Field(..., description="Escenario pesimista: valor final percentil 10.")
    p50: float = Field(..., description="Escenario central: valor final mediano.")
    p90: float = Field(..., description="Escenario optimista: valor final percentil 90.")
    media: float | None = Field(None, description="Valor final promedio simulado.")
    prob_perdida: float = Field(..., description="Probabilidad de terminar con menos del monto.")
    rendimiento_total: dict[str, float] | None = Field(
        None, description="Rendimiento total (fracción) en P10/P50/P90."
    )
    rendimiento_anualizado_p50: float = Field(..., description="Rendimiento anual del P50.")
    nota_moneda: str = Field(..., description="Moneda y tipo de rendimiento proyectado.")
    version_modelo: str | None = Field(None, examples=["v2"])
    fecha_condiciones: str | None = Field(
        None, description="Fecha de las condiciones de mercado usadas para el año 1."
    )
    n_sims: int | None = Field(None, description="Número de trayectorias simuladas.")
    tasa_anual_pct: float | None = Field(None, description="Tasa de CETES usada (solo CETES).")
    inflacion_anual_supuesta: float | None = Field(None, description="Solo CETES.")
    valor_real_final: float | None = Field(
        None, description="Valor final descontando inflación (solo CETES)."
    )
    trayectorias: TrayectoriasOut
    supuestos: str = Field(..., description="Supuestos del cálculo.")
    aviso: str = Field(AVISO, description="Aviso legal.")
    creado_en: datetime
