"""Модули объекта: дизайн, материалы, контроль, приёмщик — включаются по объектам;
готовые наборы по ролям; ссылка на проект своего дизайнера

Revision ID: 0026
Revises: 0025
Create Date: 2026-12-06 06:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision: str = "0026"
down_revision: str | None = "0025"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "objects",
        sa.Column(
            "modules",
            pg.JSONB(),
            nullable=False,
            server_default=sa.text('\'["design", "materials", "nadzor", "inspector"]\'::jsonb'),
        ),
    )
    op.add_column(
        "objects",
        sa.Column("modules_preset", sa.String(10), nullable=False, server_default="customer"),
    )
    op.add_column("objects", sa.Column("own_design_url", sa.String(1000)))
    op.add_column("objects", sa.Column("own_design_note", sa.String(1000)))


def downgrade() -> None:
    op.drop_column("objects", "own_design_note")
    op.drop_column("objects", "own_design_url")
    op.drop_column("objects", "modules_preset")
    op.drop_column("objects", "modules")
