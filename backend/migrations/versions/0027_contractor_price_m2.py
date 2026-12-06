"""Маркетплейс: цена работ за м² «от» на витрине подрядчика

Revision ID: 0027
Revises: 0026
Create Date: 2026-12-06 06:30:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0027"
down_revision: str | None = "0026"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("contractor_profiles", sa.Column("price_m2_kop", sa.BigInteger(), nullable=True))


def downgrade() -> None:
    op.drop_column("contractor_profiles", "price_m2_kop")
