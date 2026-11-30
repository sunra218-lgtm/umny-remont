"""Мебель «Люкс» и работа дизайнера оплачиваются через безопасную сделку банка

Revision ID: 0019
Revises: 0018
Create Date: 2026-11-30 05:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    for column, table in (
        ("furniture_order_id", "furniture_orders"),
        ("designer_contract_id", "designer_contracts"),
    ):
        op.add_column("payments", sa.Column(column, postgresql.UUID(as_uuid=True), nullable=True))
        op.create_foreign_key(
            op.f(f"fk_payments_{column}_{table}"), "payments", table, [column], ["id"]
        )
        op.create_index(op.f(f"ix_payments_{column}"), "payments", [column])
    # Реквизиты дизайнера для выплаты: ИНН самозанятого/ИП и код получателя в банке.
    op.add_column("designer_profiles", sa.Column("inn", sa.String(length=12), nullable=True))
    op.add_column(
        "designer_profiles", sa.Column("bank_partner_id", sa.String(length=64), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("designer_profiles", "bank_partner_id")
    op.drop_column("designer_profiles", "inn")
    for column, table in (
        ("designer_contract_id", "designer_contracts"),
        ("furniture_order_id", "furniture_orders"),
    ):
        op.drop_index(op.f(f"ix_payments_{column}"), table_name="payments")
        op.drop_constraint(op.f(f"fk_payments_{column}_{table}"), "payments", type_="foreignkey")
        op.drop_column("payments", column)
