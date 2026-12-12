"""Письма магазинам: адресные деловые письма о партнёрстве из админки

Revision ID: 0035
Revises: 0034
Create Date: 2026-12-12 06:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0035"
down_revision: str | None = "0034"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "store_letters",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("num", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(150), nullable=False),
        sa.Column("category", sa.String(300), nullable=False, server_default=""),
        sa.Column("market", sa.String(150), nullable=False, server_default=""),
        sa.Column("contact_hint", sa.Text(), nullable=False, server_default=""),
        sa.Column("info", sa.Text(), nullable=False, server_default=""),
        sa.Column("priority", sa.Integer(), nullable=False, server_default="3"),
        sa.Column("email", sa.String(254)),
        sa.Column("lang", sa.String(2), nullable=False, server_default="ru"),
        sa.Column("subject", sa.String(300), nullable=False, server_default=""),
        sa.Column("body", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(20), nullable=False, server_default="new"),
        sa.Column("queued_at", sa.DateTime(timezone=True)),
        sa.Column("sent_at", sa.DateTime(timezone=True)),
        sa.Column("message_id", sa.String(300)),
        sa.Column("error", sa.Text()),
        sa.Column("replied_at", sa.DateTime(timezone=True)),
        sa.Column("reply_from", sa.String(300)),
        sa.Column("reply_subject", sa.String(500)),
        sa.Column("reply_text", sa.Text()),
        sa.Column("note", sa.Text()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_store_letters_status", "store_letters", ["status"])


def downgrade() -> None:
    op.drop_index("ix_store_letters_status", table_name="store_letters")
    op.drop_table("store_letters")
