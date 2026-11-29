"""Мира помнит разговор: сообщения чата по объекту хранятся на сервере

Revision ID: 0018
Revises: 0017
Create Date: 2026-11-29 17:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "mira_messages",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("object_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("role", sa.String(length=10), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("by", sa.String(length=20), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["object_id"],
            ["objects.id"],
            name=op.f("fk_mira_messages_object_id_objects"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_mira_messages_user_id_users")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_mira_messages")),
    )
    op.create_index(
        op.f("ix_mira_messages_object_id"), "mira_messages", ["object_id"], unique=False
    )
    op.create_index(op.f("ix_mira_messages_user_id"), "mira_messages", ["user_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_mira_messages_user_id"), table_name="mira_messages")
    op.drop_index(op.f("ix_mira_messages_object_id"), table_name="mira_messages")
    op.drop_table("mira_messages")
