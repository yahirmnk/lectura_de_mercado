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


class AccionesOut(BaseModel):
    """Modelo de acciones individuales (MSFT, NVDA, WALMEX.MX): validación y test único."""

    version_evaluada: str | None = Field(None, examples=["acciones-v1"])
    version_produccion: str | None = Field(None, examples=["acciones-v1-prod"])
    horizonte: str = Field("largo_12m", description="Único horizonte de las acciones.")
    target: str | None = None
    acciones: list[str] = []
    monedas: dict[str, str] = Field({}, description="Moneda por acción (WALMEX.MX en MXN).")
    criterio_eleccion: str | None = None
    alternativas_candidatas: dict[str, str] = Field(
        {}, description="(a) baseline propio, (b) LightGBM apilado, (c) referencia de índices."
    )
    alternativa_por_accion: dict[str, str] = Field(
        {}, description="Alternativa elegida por validación walk-forward para cada acción."
    )
    periodo_test: dict[str, Any] | None = None
    metricas_validacion: dict[str, Any] = Field(
        {}, description="{global|acción: {baseline|modelo|referencia_indices: métricas}}."
    )
    metricas_test: dict[str, Any] = Field(
        {}, description="{acción: {alternativa_elegida, baseline, modelo?: métricas}} (test único)."
    )
    resumen_test: dict[str, dict[str, Any]] = Field(
        {}, description="Por acción: pinball de test del modelo y del baseline y si ganó."
    )
    conclusion: str = Field("", description="Lectura honesta del test, generada con los números.")
    perdieron_en_test: list[str] = Field(
        [], description="Acciones cuya alternativa elegida perdió contra su baseline en test."
    )
    nota_perdida_test: str | None = None
    nota_sesgo: str | None = Field(None, description="Sesgo de supervivencia.")
    nota_adr008: str | None = None
    nota_produccion: str | None = None


class KMeansAccionesOut(BaseModel):
    """K-Means de perfiles de riesgo con acciones (el que usa GET /instrumentos)."""

    version: str | None = Field(None, examples=["acciones-v1-prod"])
    k_elegido: int | None = Field(None, examples=[3])
    k_optimo_metricas: int | None = Field(
        None, examples=[6], description="k que elegían Silueta + Davies-Bouldin (codo desempata)."
    )
    justificacion_optimo: str | None = None
    k_fijado_por_interpretabilidad: bool = Field(
        False, description="True si k se fijó por interpretabilidad y difiere del óptimo."
    )
    k_silueta_maxima: int | None = Field(None, description="k con la Silueta más alta.")
    en_borde_del_rango: bool = Field(False, description="True si k está en un extremo del rango.")
    justificacion: str | None = None
    variables: list[str] = []
    n_observaciones: int | None = None
    metricas_por_k: list[dict[str, Any]] = Field(
        [], description="Inercia (codo), Silueta y Davies-Bouldin por k."
    )
    perfiles: list[dict[str, Any]] = Field([], description="Perfil y métricas por instrumento.")
    comparacion_version_previa: dict[str, Any] = {}
    instrumentos_que_cambian_etiqueta: list[str] = []
    advertencia: str = Field(
        "", description="k fijado vs óptimo, borde del rango y cambio de etiquetas."
    )
    nota: str | None = None


class CortoOut(BaseModel):
    """Modelo de corto plazo (1 y 3 meses): validación y test único por horizonte."""

    version_evaluada: str | None = Field(None, examples=["corto-v1"])
    version_produccion: str | None = Field(None, examples=["corto-v1-prod"])
    criterio_eleccion: str | None = None
    horizontes: dict[str, dict[str, Any]] = Field(
        {},
        description="{1m|3m: {conjunto_elegido, periodo_test, validacion, test, conclusion, "
        "shap_top}}; `test` trae modelo y baseline, global y por índice.",
    )
    conclusion: str = Field("", description="Lectura honesta del test, generada con los números.")
    p50_ixic_menos_gspc_log: dict[str, float | None] = Field(
        {}, description="Diferencia de medianas Nasdaq − S&P 500 en las condiciones actuales."
    )
    nota_mediana: str | None = Field(None, description="Limitación: P50 idéntica entre índices.")
    nota_adr008: str | None = None
    nota_produccion: str | None = None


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
    acciones: AccionesOut | None = Field(
        None, description="Acciones individuales (None si no hay metadata de acciones)."
    )
    kmeans_acciones: KMeansAccionesOut | None = Field(
        None, description="K-Means con acciones, k = 3 fijado (None si no existe)."
    )
    corto: CortoOut | None = Field(
        None, description="Modelo de corto plazo 1m/3m (None si no hay metadata)."
    )
