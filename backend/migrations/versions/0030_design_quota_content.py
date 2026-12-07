"""Лимиты дизайна по тарифу и библиотека контента: стиль у картинок, история роликов по
дизайну, непринятые варианты с согласия клиента, новое согласие design_content

Revision ID: 0030
Revises: 0029
Create Date: 2026-12-07 05:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql as pg

revision: str = "0030"
down_revision: str | None = "0029"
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
    op.execute("ALTER TYPE consent_type ADD VALUE IF NOT EXISTS 'design_content'")
    op.add_column("design_renders", sa.Column("style", sa.String(20), nullable=True))
    # Старые картинки: стиль берём из обезличенного описания, которое ушло в нейросеть.
    op.execute(
        """
        UPDATE design_renders SET style = left(prompt::jsonb ->> 'style', 20)
        WHERE prompt LIKE '{%' AND prompt::jsonb ? 'style'
        """
    )
    op.execute(
        """
        UPDATE design_renders r SET style = p.style
        FROM design_projects p WHERE r.project_id = p.id AND r.style IS NULL
        """
    )
    op.create_table(
        "design_videos",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "project_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("design_projects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("style", sa.String(20), nullable=True),
        sa.Column("job_id", sa.String(100), nullable=True),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("url", sa.String(500), nullable=True),
        *_ts(),
    )
    op.create_index("ix_design_videos_project_id", "design_videos", ["project_id"])
    op.create_index("ix_design_videos_job_id", "design_videos", ["job_id"])
    # Ролики, заказанные до этой версии, — чтобы их тоже считать по тарифу.
    op.execute(
        """
        INSERT INTO design_videos (id, project_id, version, style, job_id, status, url)
        SELECT gen_random_uuid(), id, version, style, video_job_id, video_status, video_url
        FROM design_projects WHERE video_status IS NOT NULL
        """
    )
    op.create_table(
        "content_items",
        sa.Column("id", pg.UUID(as_uuid=True), primary_key=True),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column(
            "render_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("design_renders.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "video_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("design_videos.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "object_id",
            pg.UUID(as_uuid=True),
            sa.ForeignKey("objects.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("style", sa.String(20), nullable=True),
        sa.Column("room_type", sa.String(30), nullable=True),
        sa.Column("storage_key", sa.String(300), nullable=True),
        sa.Column("url", sa.String(500), nullable=True),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("consent_version", sa.String(20), nullable=False),
        sa.Column("consent_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("used_in", sa.String(100), nullable=True),
        *_ts(),
        sa.UniqueConstraint("render_id", name="uq_content_items_render_id"),
        sa.UniqueConstraint("video_id", name="uq_content_items_video_id"),
    )
    op.create_index("ix_content_items_object_id", "content_items", ["object_id"])
    op.create_index("ix_content_items_status", "content_items", ["status"])


def downgrade() -> None:
    op.drop_table("content_items")
    op.drop_table("design_videos")
    op.drop_column("design_renders", "style")
    # Значение перечисления consent_type PostgreSQL удалить не умеет — остаётся.
