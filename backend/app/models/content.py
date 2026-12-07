"""Ролики дизайн-проектов и библиотека контента из непринятых вариантов дизайна.

* ``DesignVideo`` — каждый заказанный ролик по дизайну. Нужен, чтобы считать ролики по тарифу
  и не терять прежние ролики, когда клиент меняет отделку (в ``design_projects`` хранится
  только последний).
* ``ContentItem`` — картинка или ролик, от которых клиент отказался (поменял отделку или
  стиль), если клиент дал отдельное согласие на их использование. Из них мы делаем свои
  ролики: админка → «Дизайн и контент». Без данных клиента: ни имени, ни адреса, ни плана.
"""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk


class DesignVideo(UUIDPk, Timestamps, Base):
    __tablename__ = "design_videos"

    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("design_projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    style: Mapped[str | None] = mapped_column(String(20))
    job_id: Mapped[str | None] = mapped_column(String(100), index=True)
    # processing → done | failed
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="processing")
    url: Mapped[str | None] = mapped_column(String(500))


class ContentItem(UUIDPk, Timestamps, Base):
    __tablename__ = "content_items"

    # image | video
    kind: Mapped[str] = mapped_column(String(10), nullable=False)
    # Откуда взяли. Ссылки обнуляются при удалении проекта, сам материал остаётся.
    render_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("design_renders.id", ondelete="SET NULL"), unique=True
    )
    video_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("design_videos.id", ondelete="SET NULL"), unique=True
    )
    object_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("objects.id", ondelete="SET NULL"), index=True
    )
    # Только обезличенное: стиль и тип комнаты (не название, которое мог вписать клиент).
    style: Mapped[str | None] = mapped_column(String(20))
    room_type: Mapped[str | None] = mapped_column(String(30))
    storage_key: Mapped[str | None] = mapped_column(String(300))
    url: Mapped[str | None] = mapped_column(String(500))
    # new — ждёт просмотра; ok — подходит для роликов; excluded — убрали вручную;
    # withdrawn — клиент отозвал согласие; used — передано в контент-завод или выгружено.
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="new", index=True)
    consent_version: Mapped[str] = mapped_column(String(20), nullable=False)
    consent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    used_in: Mapped[str | None] = mapped_column(String(100))
