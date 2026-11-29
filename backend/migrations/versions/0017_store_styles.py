"""Стили товаров тестового магазина: берём из фида, бетон и графит больше не попадают в японди

Revision ID: 0017
Revises: 0016
Create Date: 2026-11-29 06:00:00

При обновлении фида стили не перезаписываются (их может поправить менеджер), поэтому уже
загруженный тестовый магазин пересчитываем один раз по стилям из его фида. Реальные магазины
не трогаем.
"""

import json
from collections.abc import Sequence
from pathlib import Path

import sqlalchemy as sa
from alembic import op

from app.modules.design.stores import parse_yml

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TEST_STORE = "Тестовый магазин отделки"
FEED = Path(__file__).resolve().parents[2] / "app" / "seed_data" / "test_store.yml"


def upgrade() -> None:
    styles = {o.title: o.styles for o in parse_yml(FEED.read_bytes()).offers if o.styles}
    conn = op.get_bind()
    rows = conn.execute(
        sa.text("SELECT id, title FROM design_materials WHERE store_title = :s"),
        {"s": TEST_STORE},
    ).all()
    for id_, title in rows:
        if title in styles:
            conn.execute(
                sa.text("UPDATE design_materials SET styles = CAST(:st AS jsonb) WHERE id = :id"),
                {"st": json.dumps(styles[title]), "id": id_},
            )


def downgrade() -> None:
    pass
