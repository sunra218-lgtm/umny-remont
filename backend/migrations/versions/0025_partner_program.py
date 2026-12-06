"""Партнёрская программа: партнёры, приведённые клиенты, начисления, выплаты;
акция «первый объект строителя бесплатно»

Revision ID: 0025
Revises: 0024
Create Date: 2026-12-06 03:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision: str = "0025"
down_revision: str | None = "0024"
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
    op.add_column("supervision_plans", sa.Column("promo", sa.String(20), nullable=True))
    op.create_table(
        "partners",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("code", sa.String(20), nullable=False),
        sa.Column("kind", sa.String(15), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("rate_pct", sa.Numeric(5, 2)),
        sa.Column("months", sa.Integer()),
        sa.Column("admin_note", sa.Text()),
        sa.Column("offer_version", sa.String(20), nullable=False),
        sa.Column("offer_accepted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("offer_accepted_ip", pg.INET()),
        sa.Column("payee_type", sa.String(15)),
        sa.Column("payee_name", sa.String(300)),
        sa.Column("payee_inn", sa.String(12)),
        sa.Column("bank_name", sa.String(200)),
        sa.Column("bank_bik", sa.String(9)),
        sa.Column("bank_account", sa.String(20)),
        sa.Column("payout_email", sa.String(254)),
        sa.Column("payout_consent_version", sa.String(20)),
        sa.Column("payout_consent_at", sa.DateTime(timezone=True)),
        sa.Column("payout_consent_ip", pg.INET()),
        *_ts(),
        sa.UniqueConstraint("user_id", name="uq_partners_user_id"),
        sa.UniqueConstraint("code", name="uq_partners_code"),
    )
    op.create_table(
        "partner_referrals",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "partner_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("partners.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "client_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("source", sa.String(10), nullable=False),
        sa.Column("utm", pg.JSONB()),
        sa.Column("ip", pg.INET()),
        sa.Column("reward_until", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("flagged", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column("flag_reason", sa.String(300)),
        sa.Column("reviewed_by", pg.UUID(as_uuid=True), sa.ForeignKey("users.id")),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
        *_ts(),
        sa.UniqueConstraint("client_id", name="uq_partner_referrals_client_id"),
    )
    op.create_index("ix_partner_referrals_partner_id", "partner_referrals", ["partner_id"])
    op.create_table(
        "partner_payouts",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "partner_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("partners.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("paid_by", pg.UUID(as_uuid=True), sa.ForeignKey("users.id")),
        sa.Column("reference", sa.String(200)),
        sa.Column("receipt", sa.String(500)),
        sa.Column("note", sa.Text()),
        sa.Column("payee_snapshot", pg.JSONB()),
        *_ts(),
    )
    op.create_index("ix_partner_payouts_partner_id", "partner_payouts", ["partner_id"])
    op.create_table(
        "partner_rewards",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "partner_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("partners.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "referral_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("partner_referrals.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "charge_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("platform_charges.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("base_minor", sa.BigInteger(), nullable=False),
        sa.Column("rate_pct", sa.Numeric(5, 2), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("available_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("approved_at", sa.DateTime(timezone=True)),
        sa.Column("approved_by", pg.UUID(as_uuid=True), sa.ForeignKey("users.id")),
        sa.Column("payout_id", pg.UUID(as_uuid=True), sa.ForeignKey("partner_payouts.id")),
        sa.Column("cancel_reason", sa.String(300)),
        *_ts(),
        sa.UniqueConstraint("charge_id", "kind", name="uq_partner_rewards_charge_id_kind"),
    )
    op.create_index("ix_partner_rewards_partner_id", "partner_rewards", ["partner_id"])
    op.create_index("ix_partner_rewards_referral_id", "partner_rewards", ["referral_id"])
    op.create_index("ix_partner_rewards_status", "partner_rewards", ["status"])
    op.create_index("ix_partner_rewards_payout_id", "partner_rewards", ["payout_id"])


def downgrade() -> None:
    op.drop_table("partner_rewards")
    op.drop_table("partner_payouts")
    op.drop_table("partner_referrals")
    op.drop_table("partners")
    op.drop_column("supervision_plans", "promo")
