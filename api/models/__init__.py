"""Modelos SQLAlchemy 2 de ProyectaIA (importarlos registra las tablas en `Base.metadata`)."""

from api.models.tablas import (
    Base,
    EtlRun,
    Instrumento,
    Modelo,
    Prediccion,
    Simulacion,
    Usuario,
)

__all__ = ["Base", "EtlRun", "Instrumento", "Modelo", "Prediccion", "Simulacion", "Usuario"]
