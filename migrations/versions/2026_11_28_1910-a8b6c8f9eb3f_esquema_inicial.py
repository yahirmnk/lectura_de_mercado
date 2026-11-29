"""Esquema inicial: usuarios, instrumentos, simulaciones, predicciones, etl_runs, modelos.

Incluye la extensión pgvector (`vector`) para futuras búsquedas semánticas.

Revision ID: a8b6c8f9eb3f
Revises:
Create Date: 2026-11-28 19:10:32.318688

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "a8b6c8f9eb3f"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Crea la extensión vector y las tablas."""
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table(
        "etl_runs",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column(
            "inicio", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("fin", sa.DateTime(timezone=True), nullable=True),
        sa.Column("estado", sa.String(length=20), nullable=False),
        sa.Column(
            "resumen",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=True,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_etl_runs")),
    )
    op.create_index(op.f("ix_etl_runs_inicio"), "etl_runs", ["inicio"], unique=False)
    op.create_table(
        "instrumentos",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("clave", sa.String(length=20), nullable=False),
        sa.Column("nombre", sa.String(length=120), nullable=False),
        sa.Column("tipo", sa.String(length=20), nullable=False),
        sa.Column("moneda", sa.String(length=3), nullable=False),
        sa.Column("indice_referencia", sa.String(length=20), nullable=True),
        sa.Column("perfil_riesgo", sa.String(length=20), nullable=True),
        sa.Column("pct_ventanas_agresivo", sa.Float(), nullable=True),
        sa.Column("rendimiento_anual", sa.Float(), nullable=True),
        sa.Column("volatilidad_anual", sa.Float(), nullable=True),
        sa.Column("drawdown_maximo", sa.Float(), nullable=True),
        sa.Column("sharpe", sa.Float(), nullable=True),
        sa.Column("n_ventanas", sa.Integer(), nullable=True),
        sa.Column("activo", sa.Boolean(), server_default="true", nullable=False),
        sa.Column(
            "actualizado_en",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_instrumentos")),
        sa.UniqueConstraint("clave", name=op.f("uq_instrumentos_clave")),
    )
    op.create_index(
        op.f("ix_instrumentos_perfil_riesgo"), "instrumentos", ["perfil_riesgo"], unique=False
    )
    op.create_table(
        "modelos",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("version", sa.String(length=20), nullable=False),
        sa.Column("tipo", sa.String(length=20), nullable=False),
        sa.Column("fecha_entrenamiento", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "metricas",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=True,
        ),
        sa.Column(
            "metadata",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=True,
        ),
        sa.Column("ruta_s3", sa.String(length=255), nullable=True),
        sa.Column("activo", sa.Boolean(), server_default="false", nullable=False),
        sa.Column(
            "registrado_en",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_modelos")),
        sa.UniqueConstraint("version", name=op.f("uq_modelos_version")),
    )
    op.create_table(
        "usuarios",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("alias", sa.String(length=40), nullable=True),
        sa.Column("perfil_riesgo", sa.String(length=20), nullable=True),
        sa.Column(
            "creado_en", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_usuarios")),
    )
    op.create_table(
        "simulaciones",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("usuario_id", sa.Uuid(), nullable=True),
        sa.Column("instrumento_id", sa.Integer(), nullable=False),
        sa.Column("monto", sa.Numeric(precision=16, scale=2), nullable=False),
        sa.Column("plazo_anios", sa.Float(), nullable=False),
        sa.Column("version_modelo", sa.String(length=20), nullable=True),
        sa.Column(
            "resultado",
            sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql"),
            nullable=False,
        ),
        sa.Column(
            "creado_en", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["instrumento_id"],
            ["instrumentos.id"],
            name=op.f("fk_simulaciones_instrumento_id_instrumentos"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["usuario_id"],
            ["usuarios.id"],
            name=op.f("fk_simulaciones_usuario_id_usuarios"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_simulaciones")),
    )
    op.create_index(op.f("ix_simulaciones_creado_en"), "simulaciones", ["creado_en"], unique=False)
    op.create_index(
        op.f("ix_simulaciones_instrumento_id"), "simulaciones", ["instrumento_id"], unique=False
    )
    op.create_index(
        "ix_simulaciones_usuario_creado", "simulaciones", ["usuario_id", "creado_en"], unique=False
    )
    op.create_index(
        op.f("ix_simulaciones_version_modelo"), "simulaciones", ["version_modelo"], unique=False
    )
    op.create_table(
        "predicciones",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("simulacion_id", sa.Uuid(), nullable=False),
        sa.Column("p10", sa.Float(), nullable=False),
        sa.Column("p50", sa.Float(), nullable=False),
        sa.Column("p90", sa.Float(), nullable=False),
        sa.Column("prob_perdida", sa.Float(), nullable=False),
        sa.Column("rendimiento_anualizado_p50", sa.Float(), nullable=False),
        sa.Column("nota_moneda", sa.Text(), nullable=True),
        sa.Column(
            "creado_en", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.ForeignKeyConstraint(
            ["simulacion_id"],
            ["simulaciones.id"],
            name=op.f("fk_predicciones_simulacion_id_simulaciones"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_predicciones")),
        sa.UniqueConstraint("simulacion_id", name=op.f("uq_predicciones_simulacion_id")),
    )


def downgrade() -> None:
    """Elimina las tablas (la extensión vector se conserva: puede usarla otra cosa)."""
    op.drop_table("predicciones")
    op.drop_index(op.f("ix_simulaciones_version_modelo"), table_name="simulaciones")
    op.drop_index("ix_simulaciones_usuario_creado", table_name="simulaciones")
    op.drop_index(op.f("ix_simulaciones_instrumento_id"), table_name="simulaciones")
    op.drop_index(op.f("ix_simulaciones_creado_en"), table_name="simulaciones")
    op.drop_table("simulaciones")
    op.drop_table("usuarios")
    op.drop_table("modelos")
    op.drop_index(op.f("ix_instrumentos_perfil_riesgo"), table_name="instrumentos")
    op.drop_table("instrumentos")
    op.drop_index(op.f("ix_etl_runs_inicio"), table_name="etl_runs")
    op.drop_table("etl_runs")
