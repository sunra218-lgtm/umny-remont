"""Ракурсы комнаты: общий вид и дополнительные (от окна, от двери, из угла, крупный план)

Revision ID: 0033
Revises: 0031
Create Date: 2026-12-09 05:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0033"
down_revision: str | None = "0031"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "design_renders",
        sa.Column("view", sa.String(10), server_default="main", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("design_renders", "view")
