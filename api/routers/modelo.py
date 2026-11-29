"""Router de métricas del modelo."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from api.deps import get_estado
from api.schemas.modelo import MetricasOut
from api.services.estado import EstadoModelos
from api.services.metricas import armar_metricas
from core.config import Settings, get_settings

router = APIRouter(prefix="/modelo", tags=["Modelo"])


@router.get(
    "/metricas",
    response_model=MetricasOut,
    summary="Métricas del modelo vigente",
    description=(
        "Métricas de test de la versión evaluada (modelo LightGBM cuantílico vs baseline de "
        "cuantiles históricos, global y por índice: RMSE, R², pinball por cuantil y "
        "cobertura P10-P90), comparación de conjuntos de variables A/B/C, K-Means (k elegido "
        "con Codo, Silueta y Davies-Bouldin) y top de importancia SHAP. Incluye la nota de "
        "que producción usa la versión reentrenada con todos los datos y una conclusión "
        "honesta del desempeño.\n\n"
        "Sección `acciones`: validación walk-forward por alternativa y acción, alternativa "
        "elegida, test único por acción (modelo y baseline), conclusión (WALMEX.MX pierde en "
        "test) y nota de sesgo de supervivencia. Sección `kmeans_acciones`: K-Means con "
        "acciones (k elegido, métricas por k, perfiles por instrumento y la advertencia de que "
        "k = 6 está en el borde del rango y cambia las etiquetas)."
    ),
    responses={503: {"description": "Metadata del modelo no disponible."}},
)
def metricas(
    estado: Annotated[EstadoModelos, Depends(get_estado)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MetricasOut:
    """Métricas de la versión evaluada y nota sobre la versión servida."""
    try:
        return MetricasOut.model_validate(armar_metricas(estado.metadata, settings))
    except KeyError as exc:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            f"No hay metadata de la versión evaluada {settings.model_version_base_produccion}.",
        ) from exc
