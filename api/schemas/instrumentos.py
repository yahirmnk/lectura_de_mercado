"""Schemas de /instrumentos."""

from pydantic import BaseModel, ConfigDict, Field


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
                    "perfil_riesgo": "moderado",
                    "pct_ventanas_agresivo": 0.223,
                    "rendimiento_anual": 0.094,
                    "volatilidad_anual": 0.183,
                    "drawdown_maximo": -0.254,
                    "sharpe": 0.243,
                    "n_ventanas": 287,
                    "activo": True,
                }
            ]
        },
    )

    clave: str = Field(..., description="Identificador usado en POST /simulaciones.")
    nombre: str = Field(..., description="Nombre descriptivo.")
    tipo: str = Field(..., description="`indice`, `etf` o `bancario`.")
    moneda: str = Field(..., description="Moneda de la proyección (USD o MXN).")
    indice_referencia: str | None = Field(
        None, description="Índice cuyas condiciones usa el modelo (ETFs -> su índice)."
    )
    perfil_riesgo: str | None = Field(
        None, description="Clúster K-Means: conservador / moderado / agresivo."
    )
    pct_ventanas_agresivo: float | None = Field(
        None, description="Fracción de ventanas de 3 años clasificadas como agresivas."
    )
    rendimiento_anual: float | None = Field(None, description="Rendimiento anual histórico.")
    volatilidad_anual: float | None = Field(None, description="Volatilidad anual histórica.")
    drawdown_maximo: float | None = Field(None, description="Caída máxima típica (negativa).")
    sharpe: float | None = Field(None, description="Razón de Sharpe histórica.")
    n_ventanas: int | None = Field(None, description="Ventanas usadas en el K-Means.")
    activo: bool = Field(True, description="Disponible para simular.")


class InstrumentosOut(BaseModel):
    """Catálogo completo e indicador de la fuente de los datos."""

    fuente: str = Field(..., description="`bd` o `csv` (respaldo si la BD no responde).")
    instrumentos: list[InstrumentoOut]
