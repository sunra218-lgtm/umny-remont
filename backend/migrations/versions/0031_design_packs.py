"""Пакеты дизайна (докупка вариантов, картинок, правок) и правки через Миру

Revision ID: 0031
Revises: 0030
Create Date: 2026-12-09 04:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision: str = "0031"
down_revision: str | None = "0030"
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
    op.create_table(
        "design_packs",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "object_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("objects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "charge_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("platform_charges.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("pack_key", sa.String(20), nullable=False),
        sa.Column("title", sa.String(100), nullable=False),
        sa.Column("price_minor", sa.Integer(), nullable=False),
        sa.Column("variants", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("images", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("revisions", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("videos", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(10), nullable=False, server_default="pending"),
        sa.Column("bought_by", pg.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        *_ts(),
        sa.UniqueConstraint("charge_id", name="uq_design_packs_charge_id"),
    )
    op.create_index("ix_design_packs_object_id", "design_packs", ["object_id"])
    op.create_index("ix_design_packs_status", "design_packs", ["status"])
    op.create_table(
        "design_revisions",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "project_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("design_projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("style", sa.String(20), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("room_key", sa.String(20), nullable=True),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("created_by", pg.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        *_ts(),
    )
    op.create_index("ix_design_revisions_project_id", "design_revisions", ["project_id"])
    op.add_column(
        "design_renders",
        sa.Column(
            "revision_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("design_revisions.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index("ix_design_renders_revision_id", "design_renders", ["revision_id"])


def downgrade() -> None:
    op.drop_index("ix_design_renders_revision_id", "design_renders")
    op.drop_column("design_renders", "revision_id")
    op.drop_table("design_revisions")
    op.drop_table("design_packs")
