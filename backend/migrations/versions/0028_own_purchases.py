"""Покупки «Купил сам»: заказчик или строитель вносит чек или накладную и привязывает
позиции к строкам сметы

Revision ID: 0028
Revises: 0027
Create Date: 2026-12-06 04:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision: str = "0028"
down_revision: str | None = "0027"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "own_purchases",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "object_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("objects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("created_by", pg.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("store", sa.String(200), nullable=False),
        sa.Column("purchased_on", sa.Date(), nullable=False),
        sa.Column("doc_kind", sa.String(10), nullable=False),
        sa.Column("total_kop", sa.BigInteger(), nullable=False, server_default="0"),
        sa.Column("doc_key", sa.String(300)),
        sa.Column("doc_type", sa.String(50)),
        sa.Column("fiscal", pg.JSONB()),
        sa.Column("note", sa.Text()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_own_purchases_object_id", "own_purchases", ["object_id"])
    op.create_table(
        "own_purchase_items",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "purchase_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("own_purchases.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "estimate_item_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("estimate_items.id", ondelete="SET NULL"),
        ),
        sa.Column("title", sa.String(500), nullable=False),
        sa.Column("sku", sa.String(100)),
        sa.Column("unit", sa.String(20), nullable=False),
        sa.Column("qty", sa.Numeric(12, 3), nullable=False),
        sa.Column("unit_price_kop", sa.BigInteger(), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False, server_default="0"),
    )
    op.create_index("ix_own_purchase_items_purchase_id", "own_purchase_items", ["purchase_id"])
    op.create_index(
        "ix_own_purchase_items_estimate_item_id", "own_purchase_items", ["estimate_item_id"]
    )


def downgrade() -> None:
    op.drop_table("own_purchase_items")
    op.drop_table("own_purchases")
