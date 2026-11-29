"""Consulta del catálogo de instrumentos (BD con respaldo en CSV)."""

import logging
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from api.models import Instrumento
from api.services.catalogo import instrumentos_desde_csv
from core.config import Settings

log = logging.getLogger(__name__)


def listar_instrumentos(db: Session, settings: Settings) -> tuple[str, list[Any]]:
    """(fuente, instrumentos activos). Si la BD falla o está vacía, usa el CSV."""
    try:
        filas = list(
            db.scalars(select(Instrumento).where(Instrumento.activo).order_by(Instrumento.id))
        )
        if filas:
            return "bd", filas
    except SQLAlchemyError as exc:
        db.rollback()
        log.warning("BD no disponible para /instrumentos, se usa CSV: %s", exc)
    return "csv", instrumentos_desde_csv(settings)


def buscar_instrumento(db: Session, clave: str) -> Instrumento | None:
    """Instrumento activo por clave."""
    return db.scalar(select(Instrumento).where(Instrumento.clave == clave, Instrumento.activo))
