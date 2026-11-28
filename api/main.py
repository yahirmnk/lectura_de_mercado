"""Punto de entrada de la API de ProyectaIA."""

from fastapi import FastAPI

app = FastAPI(
    title="ProyectaIA API",
    description=(
        "API del sistema de proyección probabilística de rendimientos en instrumentos "
        "financieros mediante machine learning. Herramienta educativa: no constituye "
        "asesoría financiera."
    ),
    version="0.1.0",
)


@app.get("/salud", tags=["Sistema"], summary="Estado del servicio")
def salud() -> dict[str, str]:
    """Verifica que la API esté en línea."""
    return {"estado": "ok", "servicio": "proyectaia-api"}
