"""Schemas de /modelo/metricas."""

from typing import Any

from pydantic import BaseModel, Field


class ConjuntoOut(BaseModel):
    """Resumen de un conjunto candidato de variables (A/B/C)."""

    n_variables: int | None = None
    validacion_modelo: dict[str, Any] | None = Field(None, description="Walk-forward, modelo.")
    validacion_baseline: dict[str, Any] | None = Field(None, description="Walk-forward, baseline.")
    test_modelo: dict[str, Any] | None = Field(None, description="Test global, modelo.")
    test_baseline: dict[str, Any] | None = Field(None, description="Test global, baseline.")


class KMeansOut(BaseModel):
    """Métricas del agrupamiento de perfiles de riesgo."""

    k_elegido: int | None = None
    justificacion: str | None = None
    variables: list[str] = []
    metricas_por_k: list[dict[str, Any]] = Field(
        [], description="Inercia (codo), Silueta y Davies-Bouldin por k."
    )
    asignacion: list[dict[str, Any]] = Field([], description="Perfil por instrumento.")


class MetricasOut(BaseModel):
    """Métricas del modelo vigente (las válidas son las de la versión evaluada)."""

    version_produccion: str | None = Field(None, examples=["v2"])
    version_evaluada: str | None = Field(None, examples=["v1"])
    nota: str = Field(..., description="Relación entre la versión servida y la evaluada.")
    conclusion: str = Field(..., description="Lectura honesta de modelo vs baseline en test.")
    target: str | None = None
    periodo_test: dict[str, Any] | None = None
    metricas_test: dict[str, dict[str, Any]] = Field(
        ..., description="{modelo|baseline: {global|^GSPC|^IXIC: métricas}} (RMSE, R², pinball…)"
    )
    metricas_validacion: dict[str, Any] | None = None
    conjunto_elegido: str | None = None
    criterio_eleccion: str | None = None
    comparacion_conjuntos: dict[str, ConjuntoOut] = {}
    kmeans: KMeansOut
    shap_top: list[dict[str, Any]] = []
