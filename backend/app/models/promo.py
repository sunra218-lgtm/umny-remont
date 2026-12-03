"""Рекламные ролики о самой платформе, заказанные в контент-заводе из админки."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk


class PromoVideo(UUIDPk, Timestamps, Base):
    __tablename__ = "promo_videos"

    # clients | builders | partners | app — кому адресован ролик.
    audience: Mapped[str] = mapped_column(String(20), nullable=False)
    lang: Mapped[str] = mapped_column(String(5), nullable=False, default="ru")
    market: Mapped[str | None] = mapped_column(String(40))
    idea: Mapped[str | None] = mapped_column(Text)
    job_id: Mapped[str | None] = mapped_column(String(100))
    # processing → done | failed
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="processing", index=True
    )
    video_url: Mapped[str | None] = mapped_column(String(500))
    title: Mapped[str | None] = mapped_column(String(255))
    caption: Mapped[str | None] = mapped_column(Text)
    hashtags: Mapped[str | None] = mapped_column(String(500))
    requested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
