"""Сервис без взаиморасчётов: оплата выездов приёмщика (число выездов в счёте)

Revision ID: 0024
Revises: 0023
Create Date: 2026-12-05 16:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0024"
down_revision: str | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("platform_charges", sa.Column("visits", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("platform_charges", "visits")
