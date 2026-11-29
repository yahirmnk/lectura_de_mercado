"""Schemas de /instrumentos."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

TipoInstrumento = Literal["indice", "etf", "accion", "bancario"]


class InstrumentoOut(BaseModel):
    """Instrumento del catálogo con su perfil de riesgo (K-Means) y métricas históricas."""

    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "examples": [
                {
                    "clave": "SPY",
                    "nombre": "ETF que replica el S&P 500",
                    "tipo": "etf",
                    "moneda": "USD",
                    "indice_referencia": "^GSPC",
                    "perfil_riesgo": "moderado-conservador",
                    "pct_ventanas_agresivo": 0.0,
                    "rendimiento_anual": 0.094,
                    "volatilidad_anual": 0.183,
                    "drawdown_maximo": -0.254,
                    "sharpe": 0.243,
                    "n_ventanas": 287,
                    "activo": True,
                    "disponible": True,
                    "horizontes": ["largo_12m"],
                    "nota_sesgo": None,
                },
                {
                    "clave": "NVDA",
                    "nombre": "Acción individual · empresa de semiconductores (EE. UU.)",
                    "tipo": "accion",
                    "moneda": "USD",
                    "indice_referencia": None,
                    "perfil_riesgo": "agresivo",
                    "pct_ventanas_agresivo": 0.634,
                    "rendimiento_anual": 0.381,
                    "volatilidad_anual": 0.524,
                    "drawdown_maximo": -0.565,
                    "sharpe": 0.740,
                    "n_ventanas": 287,
                    "activo": True,
                    "disponible": True,
                    "horizontes": ["largo_12m"],
                    "nota_sesgo": "Acción individual: esta empresa se eligió sabiendo que hoy "
                    "es exitosa (sesgo de supervivencia)...",
                },
            ]
        },
    )

    clave: str = Field(..., description="Identificador usado en POST /simulaciones.")
    nombre: str = Field(..., description="Nombre descriptivo (genérico, sin marcas).")
    tipo: TipoInstrumento = Field(..., description="`indice`, `etf`, `accion` o `bancario`.")
    moneda: Literal["USD", "MXN"] = Field(..., description="Moneda de la proyección.")
    indice_referencia: str | None = Field(
        None,
        description="Índice cuyas condiciones usa el modelo (ETFs -> su índice; None en "
        "acciones y CETES).",
    )
    perfil_riesgo: str | None = Field(
        None,
        description="Clúster K-Means (ver `version_kmeans` y `k`): con k = 6, conservador / "
        "moderado-conservador / moderado / moderado-agresivo / agresivo / muy agresivo.",
    )
    pct_ventanas_agresivo: float | None = Field(
        None,
        description="Fracción de ventanas de 3 años en clústeres agresivos (agresivo + muy "
        "agresivo).",
    )
    rendimiento_anual: float | None = Field(None, description="Rendimiento anual histórico.")
    volatilidad_anual: float | None = Field(None, description="Volatilidad anual histórica.")
    drawdown_maximo: float | None = Field(None, description="Caída máxima típica (negativa).")
    sharpe: float | None = Field(None, description="Razón de Sharpe histórica.")
    n_ventanas: int | None = Field(None, description="Ventanas usadas en el K-Means.")
    activo: bool = Field(True, description="Registrado como activo en el catálogo.")
    disponible: bool = Field(
        False,
        description="True si se puede simular ahora (sus modelos están cargados). Una acción "
        "sin artefactos aparece con `disponible = false`.",
    )
    horizontes: list[str] = Field(
        default_factory=list,
        description="Horizontes simulables ahora para este instrumento (acciones: solo "
        "`largo_12m`; CETES28: todos). Vacía si no está disponible.",
        examples=[["largo_12m"]],
    )
    nota_sesgo: str | None = Field(
        None,
        description="Solo acciones: aviso de sesgo de supervivencia y concentración del riesgo.",
    )


class InstrumentosOut(BaseModel):
    """Catálogo completo, fuente de los datos y K-Means del que salen los perfiles."""

    fuente: str = Field(..., description="`bd` o `csv` (respaldo si la BD no responde).")
    version_kmeans: str | None = Field(
        None,
        description="Versión de modelo cuyo K-Means asigna los perfiles (la de acciones si "
        "existe; si no, la de producción).",
        examples=["acciones-v1-prod"],
    )
    k: int | None = Field(None, description="Número de clústeres de ese K-Means.", examples=[6])
    instrumentos: list[InstrumentoOut]
