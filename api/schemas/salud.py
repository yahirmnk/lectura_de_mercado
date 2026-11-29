"""Schemas de /salud."""

from pydantic import BaseModel, ConfigDict, Field


class SaludOut(BaseModel):
    """Estado del servicio, del modelo cargado y de la BD."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "estado": "ok",
                    "servicio": "proyectaia-api",
                    "modelo_cargado": True,
                    "version_modelo": "v2",
                    "bd_conectada": True,
                    "horizontes_disponibles": ["largo_12m"],
                    "acciones_disponibles": True,
                    "estrategia_disponible": True,
                }
            ]
        }
    )

    estado: str = Field(..., description="`ok` si la API responde.")
    servicio: str = Field("proyectaia-api", description="Nombre del servicio.")
    modelo_cargado: bool = Field(..., description="True si el contexto de Monte Carlo cargó.")
    version_modelo: str | None = Field(None, description="Versión de modelo servida.")
    bd_conectada: bool = Field(..., description="True si PostgreSQL responde a `SELECT 1`.")
    horizontes_disponibles: list[str] = Field(
        default_factory=list,
        description="Horizontes simulables ahora (ver GET /simulaciones/horizontes); vacía "
        "si el modelo no está cargado.",
        examples=[["largo_12m", "corto_3m", "corto_1m"]],
    )
    acciones_disponibles: bool = Field(
        False,
        description="True si se cargaron los modelos de acciones individuales (MSFT, NVDA, "
        "WALMEX.MX; solo horizonte largo_12m).",
    )
    estrategia_disponible: bool = Field(
        False,
        description="True si se cargó el backtest de la estrategia (GET /estrategia/backtest).",
    )
