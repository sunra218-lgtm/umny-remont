"""Сквозной путь дизайна: каталоги магазинов, прайсы бригад, смета и корзина из дизайна

Revision ID: 0015
Revises: 0014
Create Date: 2026-11-29 04:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Каталоги магазинов.
    op.create_table(
        "store_feeds",
        sa.Column("code", sa.String(length=30), nullable=False),
        sa.Column("title", sa.String(length=100), nullable=False),
        sa.Column("url", sa.String(length=500), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_result", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_store_feeds")),
        sa.UniqueConstraint("code", name=op.f("uq_store_feeds_code")),
    )

    # Товары магазинов в каталоге отделки.
    op.alter_column(
        "design_materials",
        "sku",
        type_=sa.String(length=100),
        existing_type=sa.String(length=50),
        existing_nullable=False,
    )
    op.add_column(
        "design_materials",
        sa.Column("source", sa.String(length=40), server_default="platform", nullable=False),
    )
    op.create_index(op.f("ix_design_materials_source"), "design_materials", ["source"])
    op.add_column("design_materials", sa.Column("store_title", sa.String(length=100)))
    op.add_column("design_materials", sa.Column("url", sa.String(length=500)))
    op.add_column("design_materials", sa.Column("image_url", sa.String(length=500)))
    op.add_column(
        "design_materials",
        sa.Column("in_stock", sa.Boolean(), server_default="true", nullable=False),
    )
    op.add_column("design_materials", sa.Column("price_updated_at", sa.DateTime(timezone=True)))

    # Прайсы бригад.
    op.add_column("price_items", sa.Column("org_id", sa.UUID(), nullable=True))
    op.create_index(op.f("ix_price_items_org_id"), "price_items", ["org_id"])
    op.create_foreign_key(
        op.f("fk_price_items_org_id_organizations"),
        "price_items",
        "organizations",
        ["org_id"],
        ["id"],
        ondelete="CASCADE",
    )

    # Что собрано из дизайна.
    op.add_column("design_projects", sa.Column("pricing_org_id", sa.UUID(), nullable=True))
    op.add_column("design_projects", sa.Column("handoff_version", sa.Integer(), nullable=True))
    op.add_column("design_projects", sa.Column("handoff_at", sa.DateTime(timezone=True)))
    op.add_column("design_projects", sa.Column("handoff_org_id", sa.UUID(), nullable=True))
    op.add_column("design_projects", sa.Column("estimate_id", sa.UUID(), nullable=True))
    op.add_column("design_projects", sa.Column("order_id", sa.UUID(), nullable=True))
    op.create_foreign_key(
        op.f("fk_design_projects_pricing_org_id_organizations"),
        "design_projects",
        "organizations",
        ["pricing_org_id"],
        ["id"],
    )
    op.create_foreign_key(
        op.f("fk_design_projects_handoff_org_id_organizations"),
        "design_projects",
        "organizations",
        ["handoff_org_id"],
        ["id"],
    )
    op.create_foreign_key(
        op.f("fk_design_projects_estimate_id_estimates"),
        "design_projects",
        "estimates",
        ["estimate_id"],
        ["id"],
    )
    op.create_foreign_key(
        op.f("fk_design_projects_order_id_purchase_orders"),
        "design_projects",
        "purchase_orders",
        ["order_id"],
        ["id"],
    )


def downgrade() -> None:
    for name in ("order_id", "estimate_id", "handoff_org_id", "pricing_org_id"):
        target = {"order_id": "purchase_orders", "estimate_id": "estimates"}.get(
            name, "organizations"
        )
        op.drop_constraint(
            op.f(f"fk_design_projects_{name}_{target}"), "design_projects", type_="foreignkey"
        )
    for name in (
        "order_id",
        "estimate_id",
        "handoff_org_id",
        "handoff_at",
        "handoff_version",
        "pricing_org_id",
    ):
        op.drop_column("design_projects", name)
    op.drop_constraint(
        op.f("fk_price_items_org_id_organizations"), "price_items", type_="foreignkey"
    )
    op.drop_index(op.f("ix_price_items_org_id"), table_name="price_items")
    op.drop_column("price_items", "org_id")
    op.drop_index(op.f("ix_design_materials_source"), table_name="design_materials")
    for name in ("price_updated_at", "in_stock", "image_url", "url", "store_title", "source"):
        op.drop_column("design_materials", name)
    op.alter_column(
        "design_materials",
        "sku",
        type_=sa.String(length=50),
        existing_type=sa.String(length=100),
        existing_nullable=False,
    )
    op.drop_table("store_feeds")
