"""Tablas de la BD. Tipos portables (Uuid, JSON->JSONB en PostgreSQL) para probar con SQLite."""

import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    Numeric,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

# JSONB en PostgreSQL, JSON genérico en otros motores (pruebas con SQLite).
JSONType = JSON().with_variant(JSONB(), "postgresql")

CONVENCION_NOMBRES = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


def ahora_utc() -> datetime:
    """Fecha y hora actual con zona horaria UTC."""
    return datetime.now(UTC)


class Base(DeclarativeBase):
    """Base declarativa con convención de nombres de restricciones (migraciones estables)."""

    metadata = MetaData(naming_convention=CONVENCION_NOMBRES)


class Usuario(Base):
    """Usuario anónimo (LFPDPPP): sin nombre real, email ni CURP; alias opcional."""

    __tablename__ = "usuarios"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    alias: Mapped[str | None] = mapped_column(String(40))
    perfil_riesgo: Mapped[str | None] = mapped_column(String(20))
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, server_default=func.now()
    )

    simulaciones: Mapped[list["Simulacion"]] = relationship(back_populates="usuario")


class Instrumento(Base):
    """Catálogo de instrumentos con su perfil de riesgo (clúster K-Means) y métricas."""

    __tablename__ = "instrumentos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    clave: Mapped[str] = mapped_column(String(20), unique=True)
    nombre: Mapped[str] = mapped_column(String(120))
    tipo: Mapped[str] = mapped_column(String(20))  # indice / etf / bancario
    moneda: Mapped[str] = mapped_column(String(3))
    indice_referencia: Mapped[str | None] = mapped_column(String(20))
    perfil_riesgo: Mapped[str | None] = mapped_column(String(20), index=True)
    pct_ventanas_agresivo: Mapped[float | None] = mapped_column(Float)
    rendimiento_anual: Mapped[float | None] = mapped_column(Float)
    volatilidad_anual: Mapped[float | None] = mapped_column(Float)
    drawdown_maximo: Mapped[float | None] = mapped_column(Float)
    sharpe: Mapped[float | None] = mapped_column(Float)
    n_ventanas: Mapped[int | None] = mapped_column(Integer)
    activo: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    actualizado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, onupdate=ahora_utc, server_default=func.now()
    )

    simulaciones: Mapped[list["Simulacion"]] = relationship(back_populates="instrumento")


class Simulacion(Base):
    """Una corrida de Monte Carlo pedida por un usuario (resultado completo en JSON)."""

    __tablename__ = "simulaciones"
    __table_args__ = (Index("ix_simulaciones_usuario_creado", "usuario_id", "creado_en"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    usuario_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("usuarios.id", ondelete="SET NULL")
    )
    instrumento_id: Mapped[int] = mapped_column(
        ForeignKey("instrumentos.id", ondelete="RESTRICT"), index=True
    )
    monto: Mapped[Decimal] = mapped_column(Numeric(16, 2))
    plazo_anios: Mapped[float] = mapped_column(Float)
    # largo_12m | corto_3m | corto_1m (en corto, plazo_anios = meses / 12).
    horizonte: Mapped[str] = mapped_column(
        String(12), default="largo_12m", server_default="largo_12m"
    )
    version_modelo: Mapped[str | None] = mapped_column(String(20), index=True)
    resultado: Mapped[dict[str, Any]] = mapped_column(JSONType)
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, server_default=func.now(), index=True
    )

    usuario: Mapped[Usuario | None] = relationship(back_populates="simulaciones")
    instrumento: Mapped[Instrumento] = relationship(back_populates="simulaciones")
    prediccion: Mapped["Prediccion | None"] = relationship(
        back_populates="simulacion", cascade="all, delete-orphan", uselist=False
    )


class Prediccion(Base):
    """Cuantiles del valor final y probabilidad de pérdida de una simulación."""

    __tablename__ = "predicciones"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    simulacion_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("simulaciones.id", ondelete="CASCADE"), unique=True
    )
    p10: Mapped[float] = mapped_column(Float)
    p50: Mapped[float] = mapped_column(Float)
    p90: Mapped[float] = mapped_column(Float)
    prob_perdida: Mapped[float] = mapped_column(Float)
    rendimiento_anualizado_p50: Mapped[float] = mapped_column(Float)
    nota_moneda: Mapped[str | None] = mapped_column(Text)
    creado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, server_default=func.now()
    )

    simulacion: Mapped[Simulacion] = relationship(back_populates="prediccion")


class EtlRun(Base):
    """Bitácora de ejecuciones del ETL."""

    __tablename__ = "etl_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    inicio: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, server_default=func.now(), index=True
    )
    fin: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    estado: Mapped[str] = mapped_column(String(20), default="en_curso")  # en_curso/ok/error
    resumen: Mapped[dict[str, Any] | None] = mapped_column(JSONType)


class Modelo(Base):
    """Versiones de modelo registradas (evaluada / producción) con métricas y metadata."""

    __tablename__ = "modelos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    version: Mapped[str] = mapped_column(String(20), unique=True)
    tipo: Mapped[str] = mapped_column(String(20))  # evaluado / produccion
    fecha_entrenamiento: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    metricas: Mapped[dict[str, Any] | None] = mapped_column(JSONType)
    # `metadata` está reservado en los modelos declarativos: atributo con otro nombre.
    metadata_json: Mapped[dict[str, Any] | None] = mapped_column("metadata", JSONType)
    ruta_s3: Mapped[str | None] = mapped_column(String(255))
    activo: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    registrado_en: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=ahora_utc, server_default=func.now()
    )
