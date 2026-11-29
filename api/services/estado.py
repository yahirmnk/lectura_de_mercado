"""Carga única (al arrancar la API) del contexto de Monte Carlo y la metadata de modelos."""

import logging
from dataclasses import dataclass, field
from typing import Any

from core.config import Settings
from ml.montecarlo import ContextoMC
from ml.registry import cargar_metadata, directorio_version

log = logging.getLogger(__name__)


@dataclass
class EstadoModelos:
    """Lo que la API mantiene en memoria: contexto de producción y metadata por versión."""

    contexto: ContextoMC | None = None
    metadata: dict[str, dict[str, Any]] = field(default_factory=dict)
    errores: list[str] = field(default_factory=list)
    estrategia: dict[str, Any] | None = None  # resultados del backtest (Mejora 3)

    @property
    def modelo_cargado(self) -> bool:
        """True si hay contexto para simular."""
        return self.contexto is not None

    @property
    def estrategia_disponible(self) -> bool:
        """True si se cargaron los resultados del backtest de la estrategia."""
        return self.estrategia is not None


def cargar_estado(settings: Settings) -> EstadoModelos:
    """Carga contexto (producción, con acciones), metadata y resultados del backtest.

    Nunca lanza excepción: si faltan artefactos la API arranca sin modelo.
    """
    estado = EstadoModelos()
    versiones = (
        settings.model_version_base_produccion,
        settings.model_version_produccion,
        settings.model_version_acciones,
        settings.model_version_acciones_produccion,
        settings.model_version_corto,
        settings.model_version_corto_produccion,
    )
    for version in dict.fromkeys(versiones):
        try:
            estado.metadata[version] = cargar_metadata(directorio_version(settings, version))
        except Exception as exc:  # noqa: BLE001 - se reporta y se sigue
            estado.errores.append(f"metadata {version}: {exc}")
    try:
        from ml.montecarlo import cargar_contexto

        estado.contexto = cargar_contexto(settings)
    except Exception as exc:  # noqa: BLE001
        estado.errores.append(f"contexto {settings.model_version_produccion}: {exc}")
    try:
        from ml.estrategia import cargar_resultados_estrategia

        estado.estrategia = cargar_resultados_estrategia(settings)
    except Exception as exc:  # noqa: BLE001 - sin backtest la API arranca igual
        estado.errores.append(f"estrategia {settings.estrategia_version}: {exc}")
    if estado.contexto is not None and estado.contexto.error_acciones:
        estado.errores.append(f"acciones: {estado.contexto.error_acciones}")
    for error in estado.errores:
        log.warning("Artefacto no disponible: %s", error)
    return estado
