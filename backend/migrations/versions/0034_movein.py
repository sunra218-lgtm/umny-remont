"""«Заезжай и живи»: партнёры по категориям, комплект квартиры, картинки комнат с мебелью;
новый модуль объекта movein

Revision ID: 0034
Revises: 0033
Create Date: 2026-12-09 06:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0034"
down_revision: str | None = "0033"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NEW_DEFAULT = '\'["design", "materials", "nadzor", "inspector", "movein"]\'::jsonb'
OLD_DEFAULT = '\'["design", "materials", "nadzor", "inspector"]\'::jsonb'


def _ts() -> list[sa.Column]:
    return [
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    ]


def upgrade() -> None:
    op.create_table(
        "home_partners",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("categories", postgresql.JSONB(), server_default="[]", nullable=False),
        sa.Column("site_url", sa.String(500)),
        sa.Column("link_template", sa.String(1000), nullable=False),
        sa.Column("ad_label", sa.String(300)),
        sa.Column("perk", sa.String(200)),
        sa.Column("note", sa.Text()),
        sa.Column("sort", sa.Integer(), server_default="100", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        *_ts(),
    )
    op.create_table(
        "movein_kits",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("object_id", sa.Uuid(), sa.ForeignKey("objects.id"), nullable=False, unique=True),
        sa.Column("tier", sa.String(10), nullable=False),
        sa.Column("offered_at", sa.DateTime(timezone=True)),
        sa.Column("furniture_order_id", sa.Uuid(), sa.ForeignKey("furniture_orders.id")),
        sa.Column("handed_at", sa.DateTime(timezone=True)),
        sa.Column("created_by", sa.Uuid(), sa.ForeignKey("users.id")),
        *_ts(),
    )
    op.create_table(
        "movein_items",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "kit_id", sa.Uuid(), sa.ForeignKey("movein_kits.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("room_key", sa.String(20), nullable=False),
        sa.Column("room_name", sa.String(60), nullable=False),
        sa.Column("room_type", sa.String(20), nullable=False),
        sa.Column("category", sa.String(20), nullable=False),
        sa.Column("title", sa.String(300), nullable=False),
        sa.Column("qty", sa.Integer(), nullable=False),
        sa.Column("price_kop", sa.BigInteger(), nullable=False),
        sa.Column("partner_id", sa.Uuid(), sa.ForeignKey("home_partners.id")),
        sa.Column("link", sa.String(1000)),
        sa.Column("image_url", sa.String(500)),
        sa.Column("source", sa.String(10), nullable=False),
        sa.Column("lux_item_id", sa.Uuid(), sa.ForeignKey("furniture_items.id")),
        sa.Column("state", sa.String(10), nullable=False),
        sa.Column("visible", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("clicks", sa.Integer(), server_default="0", nullable=False),
        sa.Column("sort", sa.Integer(), nullable=False),
        *_ts(),
    )
    op.create_index("ix_movein_items_kit_id", "movein_items", ["kit_id"])
    op.create_table(
        "movein_renders",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "kit_id", sa.Uuid(), sa.ForeignKey("movein_kits.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("room_key", sa.String(20), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("prompt", sa.Text(), nullable=False),
        sa.Column("operation_id", sa.String(100)),
        sa.Column("storage_key", sa.String(300)),
        sa.Column("error", sa.String(300)),
        *_ts(),
    )
    op.create_index("ix_movein_renders_kit_id", "movein_renders", ["kit_id"])
    # Новый модуль включён у всех, кому доступно всё (заказчик сам, риелтор).
    op.alter_column("objects", "modules", server_default=sa.text(NEW_DEFAULT))
    op.execute(
        "UPDATE objects SET modules = modules || '[\"movein\"]'::jsonb "
        "WHERE modules_preset IN ('customer', 'realtor') AND NOT modules ? 'movein'"
    )


def downgrade() -> None:
    op.execute("UPDATE objects SET modules = modules - 'movein'")
    op.alter_column("objects", "modules", server_default=sa.text(OLD_DEFAULT))
    op.drop_table("movein_renders")
    op.drop_table("movein_items")
    op.drop_table("movein_kits")
    op.drop_table("home_partners")
