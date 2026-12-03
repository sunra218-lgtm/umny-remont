"""Рекламные ролики платформы из контент-завода

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-03 08:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "promo_videos",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("audience", sa.String(20), nullable=False),
        sa.Column("lang", sa.String(5), nullable=False),
        sa.Column("market", sa.String(40)),
        sa.Column("idea", sa.Text()),
        sa.Column("job_id", sa.String(100)),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("video_url", sa.String(500)),
        sa.Column("title", sa.String(255)),
        sa.Column("caption", sa.Text()),
        sa.Column("hashtags", sa.String(500)),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id")),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_promo_videos")),
    )
    op.create_index("ix_promo_videos_status", "promo_videos", ["status"])


def downgrade() -> None:
    op.drop_index("ix_promo_videos_status", table_name="promo_videos")
    op.drop_table("promo_videos")
