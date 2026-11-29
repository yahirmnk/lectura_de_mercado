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
                }
            ]
        }
    )

    estado: str = Field(..., description="`ok` si la API responde.")
    servicio: str = Field("proyectaia-api", description="Nombre del servicio.")
    modelo_cargado: bool = Field(..., description="True si el contexto de Monte Carlo cargó.")
    version_modelo: str | None = Field(None, description="Versión de modelo servida.")
    bd_conectada: bool = Field(..., description="True si PostgreSQL responde a `SELECT 1`.")
