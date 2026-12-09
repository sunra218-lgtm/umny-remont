"""Картинки комнат по фото выбранных товаров: отметка «нарисовано по фото»

Revision ID: 0031
Revises: 0030
Create Date: 2026-12-09 04:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0031"
down_revision: str | None = "0030"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "design_renders",
        sa.Column("by_photo", sa.Boolean(), server_default="false", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("design_renders", "by_photo")
