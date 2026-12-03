"""Рекламные ролики: с озвучкой или без, вертикальный или горизонтальный

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-03 09:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "promo_videos",
        sa.Column("voice", sa.Boolean(), nullable=False, server_default=sa.true()),
    )
    op.add_column(
        "promo_videos",
        sa.Column("orientation", sa.String(10), nullable=False, server_default="vertical"),
    )


def downgrade() -> None:
    op.drop_column("promo_videos", "orientation")
    op.drop_column("promo_videos", "voice")
