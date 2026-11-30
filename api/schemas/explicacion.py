"""Schemas de /explicacion."""

import uuid
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from api.schemas.comun import AVISO

Idioma = Literal["es", "en"]


class ExplicacionIn(BaseModel):
    """Indica qué resultado explicar: el id de una simulación guardada o el resultado mismo."""

    model_config = ConfigDict(
        json_schema_extra={"examples": [{"simulacion_id": "3f2b8c1e-6a4d-4c1b-9a77-2d6c1f0e9b55"}]}
    )

    simulacion_id: uuid.UUID | None = Field(None, description="Id devuelto por POST /simulaciones.")
    resultado: dict[str, Any] | None = Field(
        None,
        description="Resultado (como el de POST /simulaciones) si no se tiene el id. Debe "
        "incluir al menos instrumento, monto, plazo_anios, p10, p50, p90 y prob_perdida.",
    )
    idioma: Idioma = Field(
        "es", description="Idioma de la explicación: `es` (español, por defecto) o `en` (inglés)."
    )

    @model_validator(mode="after")
    def exactamente_uno(self) -> "ExplicacionIn":
        """Exige `simulacion_id` o `resultado` (uno de los dos)."""
        if (self.simulacion_id is None) == (self.resultado is None):
            raise ValueError("Envía exactamente uno de: simulacion_id o resultado.")
        if self.resultado is not None:
            faltan = [
                k
                for k in (
                    "instrumento",
                    "monto",
                    "plazo_anios",
                    "p10",
                    "p50",
                    "p90",
                    "prob_perdida",
                )
                if k not in self.resultado
            ]
            if faltan:
                raise ValueError(f"Al resultado le faltan campos: {', '.join(faltan)}.")
        return self


class ExplicacionOut(BaseModel):
    """Explicación en lenguaje natural del resultado."""

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "texto": "Si inviertes 10,000 USD en SPY durante 3 años...",
                    "fuente": "plantilla",
                    "modelo_llm": None,
                    "simulacion_id": "3f2b8c1e-6a4d-4c1b-9a77-2d6c1f0e9b55",
                    "aviso": AVISO,
                }
            ]
        }
    )

    texto: str = Field(..., description="Explicación para personas no expertas.")
    fuente: Literal["llm", "plantilla"] = Field(
        ..., description="`llm` si la generó Gemini; `plantilla` si no hay llave o falló."
    )
    modelo_llm: str | None = Field(None, description="Modelo de lenguaje usado (si aplica).")
    simulacion_id: uuid.UUID | None = None
    idioma: Idioma = Field("es", description="Idioma en que se generó el texto.")
    aviso: str = Field(AVISO, description="Aviso legal en el idioma pedido.")
