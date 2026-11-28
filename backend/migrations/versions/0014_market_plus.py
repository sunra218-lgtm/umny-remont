"""Маркетплейс: категории исполнителей, портфолио работами, заказы разных категорий, замена

Revision ID: 0014
Revises: 0013
Create Date: 2026-11-28 19:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Вид исполнителя: компания, бригада, мастер, архитектор, инженер, смежный специалист.
    op.alter_column(
        "contractor_profiles",
        "kind",
        type_=sa.String(length=12),
        existing_type=sa.String(length=10),
        existing_nullable=False,
        existing_server_default="company",
    )

    # Портфолио работами.
    op.create_table(
        "portfolio_works",
        sa.Column("org_id", sa.UUID(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("city", sa.String(length=100), nullable=True),
        sa.Column("area_m2", sa.Numeric(8, 2), nullable=True),
        sa.Column("days", sa.SmallInteger(), nullable=True),
        sa.Column("budget_kop", sa.BigInteger(), nullable=True),
        sa.Column("year", sa.SmallInteger(), nullable=True),
        sa.Column(
            "work_types",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="[]",
            nullable=False,
        ),
        sa.Column("object_id", sa.UUID(), nullable=True),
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
        sa.ForeignKeyConstraint(
            ["org_id"],
            ["organizations.id"],
            name=op.f("fk_portfolio_works_org_id_organizations"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["object_id"], ["objects.id"], name=op.f("fk_portfolio_works_object_id_objects")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_portfolio_works")),
    )
    op.create_index(op.f("ix_portfolio_works_org_id"), "portfolio_works", ["org_id"], unique=False)
    op.add_column("portfolio_photos", sa.Column("work_id", sa.UUID(), nullable=True))
    op.create_foreign_key(
        op.f("fk_portfolio_photos_work_id_portfolio_works"),
        "portfolio_photos",
        "portfolio_works",
        ["work_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_index(
        op.f("ix_portfolio_photos_work_id"), "portfolio_photos", ["work_id"], unique=False
    )

    # Заказы разных категорий; на объекте может быть несколько заказов.
    op.add_column(
        "market_tasks",
        sa.Column("category", sa.String(length=12), server_default="repair", nullable=False),
    )
    op.drop_constraint(op.f("uq_market_tasks_object_id"), "market_tasks", type_="unique")
    op.create_index(op.f("ix_market_tasks_object_id"), "market_tasks", ["object_id"], unique=False)
    op.create_index(
        "uq_market_task_open",
        "market_tasks",
        ["object_id", "category"],
        unique=True,
        postgresql_where=sa.text("status = 'open'"),
    )

    # Откликается организация или дизайнер лично.
    op.alter_column("market_bids", "org_id", existing_type=sa.UUID(), nullable=True)
    op.add_column("market_bids", sa.Column("designer_id", sa.UUID(), nullable=True))
    op.create_foreign_key(
        op.f("fk_market_bids_designer_id_users"), "market_bids", "users", ["designer_id"], ["id"]
    )
    op.create_unique_constraint("uq_market_bid_designer", "market_bids", ["task_id", "designer_id"])
    op.create_check_constraint(
        op.f("ck_market_bids_bid_one_bidder"),
        "market_bids",
        "num_nonnulls(org_id, designer_id) = 1",
    )

    # Отзыв — об исполнителе: прежнего подрядчика после замены тоже можно оценить.
    op.add_column("contractor_reviews", sa.Column("task_id", sa.UUID(), nullable=True))
    op.create_foreign_key(
        op.f("fk_contractor_reviews_task_id_market_tasks"),
        "contractor_reviews",
        "market_tasks",
        ["task_id"],
        ["id"],
    )
    op.drop_constraint("uq_review_object_author", "contractor_reviews", type_="unique")
    op.create_unique_constraint(
        "uq_review_object_author_org", "contractor_reviews", ["object_id", "author_id", "org_id"]
    )

    # Замена подрядчика.
    op.create_table(
        "contractor_changes",
        sa.Column("object_id", sa.UUID(), nullable=False),
        sa.Column("old_org_id", sa.UUID(), nullable=False),
        sa.Column("new_org_id", sa.UUID(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("mode", sa.String(length=10), nullable=False),
        sa.Column(
            "stages_reset",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default="[]",
            nullable=False,
        ),
        sa.Column("created_by", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("replaced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.UUID(), nullable=False),
        sa.ForeignKeyConstraint(
            ["object_id"], ["objects.id"], name=op.f("fk_contractor_changes_object_id_objects")
        ),
        sa.ForeignKeyConstraint(
            ["old_org_id"],
            ["organizations.id"],
            name=op.f("fk_contractor_changes_old_org_id_organizations"),
        ),
        sa.ForeignKeyConstraint(
            ["new_org_id"],
            ["organizations.id"],
            name=op.f("fk_contractor_changes_new_org_id_organizations"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name=op.f("fk_contractor_changes_created_by_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_contractor_changes")),
    )
    op.create_index(
        op.f("ix_contractor_changes_object_id"), "contractor_changes", ["object_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_contractor_changes_object_id"), table_name="contractor_changes")
    op.drop_table("contractor_changes")
    op.drop_constraint("uq_review_object_author_org", "contractor_reviews", type_="unique")
    op.create_unique_constraint(
        "uq_review_object_author", "contractor_reviews", ["object_id", "author_id"]
    )
    op.drop_constraint(
        op.f("fk_contractor_reviews_task_id_market_tasks"), "contractor_reviews", type_="foreignkey"
    )
    op.drop_column("contractor_reviews", "task_id")
    op.drop_constraint(op.f("ck_market_bids_bid_one_bidder"), "market_bids", type_="check")
    op.drop_constraint("uq_market_bid_designer", "market_bids", type_="unique")
    op.drop_constraint(op.f("fk_market_bids_designer_id_users"), "market_bids", type_="foreignkey")
    op.drop_column("market_bids", "designer_id")
    op.execute("DELETE FROM market_bids WHERE org_id IS NULL")
    op.alter_column("market_bids", "org_id", existing_type=sa.UUID(), nullable=False)
    op.drop_index("uq_market_task_open", table_name="market_tasks")
    op.drop_index(op.f("ix_market_tasks_object_id"), table_name="market_tasks")
    op.execute(
        "DELETE FROM market_tasks t USING market_tasks n "
        "WHERE t.object_id = n.object_id AND t.created_at < n.created_at"
    )
    op.create_unique_constraint(op.f("uq_market_tasks_object_id"), "market_tasks", ["object_id"])
    op.drop_column("market_tasks", "category")
    op.drop_index(op.f("ix_portfolio_photos_work_id"), table_name="portfolio_photos")
    op.drop_constraint(
        op.f("fk_portfolio_photos_work_id_portfolio_works"), "portfolio_photos", type_="foreignkey"
    )
    op.drop_column("portfolio_photos", "work_id")
    op.drop_index(op.f("ix_portfolio_works_org_id"), table_name="portfolio_works")
    op.drop_table("portfolio_works")
    op.alter_column(
        "contractor_profiles",
        "kind",
        type_=sa.String(length=10),
        existing_type=sa.String(length=12),
        existing_nullable=False,
        existing_server_default="company",
    )
