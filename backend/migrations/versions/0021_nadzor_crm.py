"""Модель «Надзор + CRM»: тариф надзора объекта, подписка CRM подрядчика, оплаты платформе

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-02 06:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0021"
down_revision: str | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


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
    op.add_column(
        "objects",
        sa.Column("work_model", sa.String(10), server_default="turnkey", nullable=False),
    )
    op.create_table(
        "supervision_plans",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "object_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("objects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("country", sa.String(2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("tariff", sa.String(10), nullable=False),
        sa.Column("billing", sa.String(10), nullable=False),
        sa.Column("area_m2", sa.Numeric(8, 2), nullable=False),
        sa.Column("price_m2_minor", sa.BigInteger(), nullable=False),
        sa.Column("months", sa.Integer(), nullable=False),
        sa.Column("total_minor", sa.BigInteger(), nullable=False),
        sa.Column("installment_minor", sa.BigInteger(), nullable=False),
        sa.Column("paid_minor", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("visits_included", sa.Integer(), nullable=False),
        sa.Column("cameras", sa.Integer(), server_default="0", nullable=False),
        sa.Column("status", sa.String(10), server_default="new", nullable=False),
        sa.Column("offer_version", sa.String(20), nullable=False),
        sa.Column("offer_accepted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("offer_accepted_ip", postgresql.INET()),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id")),
        *_ts(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_supervision_plans")),
        sa.UniqueConstraint("object_id", name=op.f("uq_supervision_plans_object_id")),
    )
    op.create_table(
        "crm_subscriptions",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "org_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("plan", sa.String(10), nullable=False),
        sa.Column("country", sa.String(2), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("price_minor", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(10), server_default="trial", nullable=False),
        sa.Column("paid_until", sa.DateTime(timezone=True)),
        sa.Column("offer_version", sa.String(20), nullable=False),
        sa.Column("offer_accepted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("offer_accepted_ip", postgresql.INET()),
        *_ts(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_crm_subscriptions")),
        sa.UniqueConstraint("org_id", name=op.f("uq_crm_subscriptions_org_id")),
    )
    op.create_table(
        "platform_charges",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("kind", sa.String(15), nullable=False),
        sa.Column(
            "supervision_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("supervision_plans.id", ondelete="CASCADE"),
        ),
        sa.Column(
            "subscription_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("crm_subscriptions.id", ondelete="CASCADE"),
        ),
        sa.Column("object_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("objects.id")),
        sa.Column("org_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("organizations.id")),
        sa.Column(
            "payer_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False
        ),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("purpose", sa.String(300), nullable=False),
        sa.Column("period", sa.Integer(), server_default="1", nullable=False),
        sa.Column("status", sa.String(10), server_default="pending", nullable=False),
        sa.Column("bank_op_id", sa.String(100)),
        sa.Column("pay_url", sa.String(1000)),
        sa.Column("expires_at", sa.DateTime(timezone=True)),
        sa.Column("paid_at", sa.DateTime(timezone=True)),
        sa.Column("bank_payload", postgresql.JSONB(astext_type=sa.Text())),
        *_ts(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_platform_charges")),
        sa.CheckConstraint("amount_minor > 0", name=op.f("ck_platform_charges_amount_positive")),
    )
    for col in ("supervision_id", "subscription_id", "object_id", "org_id"):
        op.create_index(op.f(f"ix_platform_charges_{col}"), "platform_charges", [col])


def downgrade() -> None:
    op.drop_table("platform_charges")
    op.drop_table("crm_subscriptions")
    op.drop_table("supervision_plans")
    op.drop_column("objects", "work_model")
