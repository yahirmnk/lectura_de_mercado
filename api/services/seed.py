"""Seed idempotente: `instrumentos` desde perfiles_riesgo.csv y `modelos` desde metadata.json.

Instrumentos: índices, ETFs, CETES28 y acciones (MSFT, NVDA, WALMEX.MX), con el perfil del
K-Means con acciones si existe (ver `api.services.catalogo.version_kmeans`).
Modelos: v1 (evaluado), v2 (producción), acciones-v1 (evaluado) y acciones-v1-prod
(producción). Las dos de producción quedan `activo = True`.

Uso manual:  uv run python -m api.services.seed
También se ejecuta al arrancar la API si `api_seed_on_startup` es True.
"""

import logging
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from api.models import Instrumento, Modelo
from api.services.catalogo import instrumentos_desde_csv
from core.config import Settings, get_settings
from ml.registry import cargar_metadata, directorio_version

log = logging.getLogger(__name__)


def _fecha(valor: str | None) -> datetime | None:
    """ISO -> datetime con zona horaria (las fechas sin zona se toman como hora local)."""
    if not valor:
        return None
    try:
        return datetime.fromisoformat(valor).astimezone()
    except ValueError:
        return None


def sembrar_instrumentos(db: Session, settings: Settings) -> int:
    """Inserta o actualiza cada instrumento del catálogo. Devuelve cuántos procesó."""
    filas = instrumentos_desde_csv(settings)
    existentes = {i.clave: i for i in db.scalars(select(Instrumento))}
    for fila in filas:
        obj = existentes.get(fila["clave"])
        if obj is None:
            db.add(Instrumento(**fila))
        else:
            for k, v in fila.items():
                # No pisar el perfil si el CSV no está disponible.
                if v is not None or k not in ("perfil_riesgo", "pct_ventanas_agresivo"):
                    setattr(obj, k, v)
    return len(filas)


def _metricas_de(meta: dict[str, Any]) -> dict[str, Any] | None:
    """Métricas relevantes de una metadata (evaluada o de producción)."""
    if "metricas_test" in meta:
        return {
            "fuente": meta.get("version"),
            "test": meta.get("metricas_test"),
            "validacion": meta.get("metricas_validacion"),
        }
    return meta.get("metricas_reportadas")


def versiones_a_registrar(settings: Settings) -> dict[str, bool]:
    """Versión -> es de producción (índices y acciones; evaluadas primero)."""
    return {
        settings.model_version_base_produccion: False,
        settings.model_version_produccion: True,
        settings.model_version_acciones: False,
        settings.model_version_acciones_produccion: True,
    }


def sembrar_modelos(db: Session, settings: Settings) -> list[str]:
    """Registra las versiones evaluadas y de producción (activas) cuyas metadata existen."""
    versiones = []
    for version, es_prod in versiones_a_registrar(settings).items():
        try:
            meta = cargar_metadata(directorio_version(settings, version))
        except FileNotFoundError:
            log.warning("Sin metadata para %s; no se registra.", version)
            continue
        datos = {
            "tipo": meta.get("tipo") or ("produccion" if es_prod else "evaluado"),
            "fecha_entrenamiento": _fecha(meta.get("fecha_entrenamiento")),
            "metricas": _metricas_de(meta),
            "metadata_json": meta,
            "ruta_s3": f"s3://{settings.s3_bucket}/models/{version}/"
            if settings.s3_bucket
            else None,
            "activo": es_prod,
        }
        obj = db.scalar(select(Modelo).where(Modelo.version == version))
        if obj is None:
            db.add(Modelo(version=version, **datos))
        else:
            for k, v in datos.items():
                setattr(obj, k, v)
        versiones.append(version)
    return versiones


def sembrar(db: Session, settings: Settings | None = None) -> dict[str, Any]:
    """Ejecuta todo el seed en una transacción."""
    settings = settings or get_settings()
    n = sembrar_instrumentos(db, settings)
    versiones = sembrar_modelos(db, settings)
    db.commit()
    return {"instrumentos": n, "modelos": versiones}


def main() -> None:
    """Punto de entrada de línea de comandos."""
    from core.db import SessionLocal

    logging.basicConfig(level=logging.INFO)
    with SessionLocal() as db:
        print(sembrar(db))


if __name__ == "__main__":
    main()
