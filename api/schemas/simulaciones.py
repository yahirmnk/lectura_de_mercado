"""Schemas de /simulaciones."""

import uuid
from datetime import datetime
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from api.schemas.comun import AVISO
from core.config import get_settings

_S = get_settings()

# Debe coincidir con `ml.montecarlo.HORIZONTES` (lo verifica una prueba).
Horizonte = Literal["largo_12m", "corto_3m", "corto_1m"]

DESCRIPCION_HORIZONTE = (
    "Horizonte del modelo: `largo_12m` (por defecto; modelo de 12 meses y el plazo lo da "
    "`plazo_anios`, de 1 a 30 años), `corto_3m` (3 meses) o `corto_1m` (1 mes). En los "
    "horizontes cortos **el plazo es el horizonte** y `plazo_anios` es opcional y se ignora. "
    "Consulte GET /simulaciones/horizontes para saber cuáles están disponibles."
)


def instrumentos_validos() -> list[str]:
    """Claves que acepta el simulador (índices, ETFs mapeados a su índice, CETES y acciones)."""
    s = get_settings()
    return [*s.ml_train_tickers, *s.ml_etf_index_map, s.cetes_instrument, *s.yf_acciones]


class SimulacionIn(BaseModel):
    """Parámetros de la simulación. El usuario es anónimo (sin datos personales)."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {"monto": 10000, "plazo_anios": 3, "instrumento": "SPY"},
                {"monto": 10000, "instrumento": "QQQ", "horizonte": "corto_3m"},
                {"monto": 10000, "plazo_anios": 3, "instrumento": "NVDA"},
                {"monto": 10000, "plazo_anios": 3, "instrumento": "WALMEX.MX"},
                {"monto": 50000, "plazo_anios": 5, "instrumento": "CETES28", "alias": "inv-01"},
            ]
        }
    )

    monto: float = Field(
        ...,
        gt=0,
        le=_S.api_monto_max,
        description="Monto inicial a invertir (USD para índices, ETFs, MSFT y NVDA; MXN para "
        "CETES28 y WALMEX.MX).",
        examples=[10000],
    )
    plazo_anios: float | None = Field(
        None,
        description=f"Plazo en años (admite fracciones, p. ej. 2.5). Obligatorio en "
        f"`largo_12m` (de {_S.api_plazo_min_anios:g} a {_S.api_plazo_max_anios:g}); en los "
        "horizontes cortos es opcional y se ignora (el plazo es el horizonte).",
        examples=[3],
    )
    horizonte: Horizonte = Field(
        "largo_12m",
        description=DESCRIPCION_HORIZONTE,
        examples=["largo_12m", "corto_3m", "corto_1m"],
    )
    instrumento: str = Field(
        ...,
        description="Clave del instrumento (ver GET /instrumentos; insensible a mayúsculas): "
        + ", ".join(instrumentos_validos())
        + ". Las acciones individuales solo admiten el horizonte `largo_12m`.",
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
        """Normaliza a la clave canónica (sin distinguir mayúsculas) y verifica que exista."""
        validos = instrumentos_validos()
        canonicas = {v.upper(): v for v in validos}
        clave = canonicas.get(valor.strip().upper())
        if clave is None:
            raise ValueError(
                f"Instrumento '{valor}' no disponible. Opciones: {', '.join(validos)}."
            )
        return clave

    @model_validator(mode="after")
    def validar_plazo(self) -> Self:
        """El plazo es obligatorio y acotado solo en el horizonte largo."""
        if self.horizonte != "largo_12m":
            return self
        minimo, maximo = _S.api_plazo_min_anios, _S.api_plazo_max_anios
        if self.plazo_anios is None:
            raise ValueError("`plazo_anios` es obligatorio con el horizonte largo_12m.")
        if not minimo <= self.plazo_anios <= maximo:
            raise ValueError(
                f"`plazo_anios` debe estar entre {minimo:g} y {maximo:g} años "
                f"(recibido: {self.plazo_anios:g})."
            )
        return self


class TrayectoriasOut(BaseModel):
    """Percentiles del valor por año y trayectorias de muestra (para graficar)."""

    t: list[float] = Field(
        ...,
        description="Tiempos en años (0, 1, 2, ... en largo; semanales, p. ej. 0, 1/48, ..., "
        "0.25, en los horizontes cortos).",
    )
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
    horizonte: Horizonte = Field(
        "largo_12m", description="Horizonte simulado (ver GET /simulaciones/horizontes)."
    )
    plazo_anios: float = Field(
        ..., description="Plazo efectivo en años (meses / 12 en corto).", examples=[3]
    )
    plazo_meses: float = Field(
        ..., description="Plazo efectivo en meses (12 * plazo_anios en largo).", examples=[36]
    )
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
    cuantiles_horizonte_simple: dict[str, float] | None = Field(
        None,
        description="Solo corto: rendimiento simple del horizonte completo en q10/q50/q90 "
        "según el modelo de corto plazo.",
        examples=[{"q10": -0.061, "q50": 0.018, "q90": 0.072}],
    )
    cuantiles_base_simple: dict[str, float] | None = Field(
        None,
        description="Solo corto: los mismos cuantiles según el baseline histórico.",
        examples=[{"q10": -0.065, "q50": 0.021, "q90": 0.081}],
    )
    tipo: str | None = Field(
        None,
        description="Tipo del instrumento: `indice`, `etf`, `accion` o `bancario`.",
        examples=["accion"],
    )
    moneda: str | None = Field(
        None,
        description="Moneda de los montos (USD o MXN; WALMEX.MX y CETES28 en MXN).",
        examples=["USD"],
    )
    nota_sesgo: str | None = Field(
        None,
        description="Solo acciones: aviso de sesgo de supervivencia y concentración (None en "
        "índices, ETFs y CETES).",
    )
    alternativa_anio1: str | None = Field(
        None,
        description="Solo acciones: qué dio los cuantiles del año 1, `modelo` (LightGBM "
        "apilado de acciones) o `baseline` (cuantiles históricos propios), según la "
        "validación walk-forward. None en el resto.",
        examples=["baseline"],
    )
    cuantiles_anio1_simple: dict[str, float] | None = Field(
        None,
        description="Largo plazo: rendimiento simple del año 1 en q10/q50/q90.",
        examples=[{"q10": -0.36, "q50": 0.41, "q90": 1.90}],
    )
    cuantiles_siguientes_simple: dict[str, float] | None = Field(
        None,
        description="Largo plazo: rendimiento simple de los años siguientes en q10/q50/q90.",
    )
    trayectorias: TrayectoriasOut
    supuestos: str = Field(..., description="Supuestos del cálculo.")
    aviso: str = Field(AVISO, description="Aviso legal.")
    creado_en: datetime


class HorizonteOut(BaseModel):
    """Un horizonte de proyección y si se puede simular ahora."""

    clave: Horizonte = Field(..., description="Valor para el campo `horizonte`.")
    etiqueta: str = Field(..., examples=["Corto plazo · 3 meses"])
    meses: int = Field(
        ..., description="Meses del horizonte del modelo (en largo el plazo lo elige el usuario)."
    )
    disponible: bool = Field(..., description="True si sus modelos están cargados.")
    motivo: str | None = Field(None, description="Por qué no está disponible (si aplica).")


class HorizontesOut(BaseModel):
    """Catálogo de horizontes que acepta POST /simulaciones."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "por_defecto": "largo_12m",
                    "horizontes": [
                        {
                            "clave": "largo_12m",
                            "etiqueta": "Largo plazo · 12 meses",
                            "meses": 12,
                            "disponible": True,
                            "motivo": None,
                        },
                        {
                            "clave": "corto_3m",
                            "etiqueta": "Corto plazo · 3 meses",
                            "meses": 3,
                            "disponible": False,
                            "motivo": "Los modelos de corto plazo aún no se han entrenado.",
                        },
                    ],
                    "nota": "CETES28 se puede simular en cualquier horizonte.",
                }
            ]
        }
    )

    por_defecto: Horizonte = Field("largo_12m", description="Horizonte si no se envía.")
    horizontes: list[HorizonteOut]
    nota: str = Field(..., description="Aclaraciones sobre la disponibilidad.")
