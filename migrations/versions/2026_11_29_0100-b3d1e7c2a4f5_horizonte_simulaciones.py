"""Columna `horizonte` en simulaciones (largo_12m | corto_3m | corto_1m).

Las filas existentes quedan como `largo_12m` (único horizonte que existía) gracias al
`server_default`.

Revision ID: b3d1e7c2a4f5
Revises: a8b6c8f9eb3f
Create Date: 2026-11-29 01:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b3d1e7c2a4f5"
down_revision: str | Sequence[str] | None = "a8b6c8f9eb3f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Agrega `simulaciones.horizonte` (no nulo, por defecto 'largo_12m')."""
    op.add_column(
        "simulaciones",
        sa.Column(
            "horizonte",
            sa.String(length=12),
            server_default="largo_12m",
            nullable=False,
        ),
    )


def downgrade() -> None:
    """Elimina `simulaciones.horizonte`."""
    op.drop_column("simulaciones", "horizonte")
