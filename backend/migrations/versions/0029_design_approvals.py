"""Удобный подбор отделки: карточка товара (артикул, характеристики, описание, фото),
утверждение позиций заказчиком, параметры дверей (ширина проёма, открывание, доборы)

Revision ID: 0029
Revises: 0028
Create Date: 2026-12-06 04:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision: str = "0029"
down_revision: str | None = "0028"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _json(name: str, default: str) -> sa.Column:
    return sa.Column(name, pg.JSONB(), nullable=False, server_default=default)


def upgrade() -> None:
    op.add_column("design_materials", sa.Column("vendor_code", sa.String(100), nullable=True))
    op.add_column("design_materials", sa.Column("description", sa.Text(), nullable=True))
    op.add_column("design_materials", _json("specs", "{}"))
    op.add_column("design_materials", _json("images", "[]"))
    op.add_column("design_projects", _json("approved", "{}"))
    op.add_column("design_projects", _json("door_opts", "{}"))


def downgrade() -> None:
    op.drop_column("design_projects", "door_opts")
    op.drop_column("design_projects", "approved")
    op.drop_column("design_materials", "images")
    op.drop_column("design_materials", "specs")
    op.drop_column("design_materials", "description")
    op.drop_column("design_materials", "vendor_code")
