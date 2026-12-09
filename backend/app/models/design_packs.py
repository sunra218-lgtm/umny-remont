"""Пакеты дизайна и правки через Миру.

* ``DesignPack`` — докупленный клиентом пакет: сколько вариантов, картинок, правок и роликов
  он добавляет к тарифу. Оплачивается как услуга платформы (``platform_charges.kind = design``);
  к лимитам прибавляется только после оплаты. Состав и цена — снимок на момент покупки:
  администратор может потом поменять пакеты, купленное не меняется.
* ``DesignRevision`` — раунд правки: клиент написал Мире, что поменять в выбранном варианте,
  нейросеть перерисовала его комнаты (картинки с ``design_renders.revision_id``). Картинки правки
  не тратят лимит картинок — тратится одна правка.
"""

import uuid

from sqlalchemy import ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk


class DesignPack(UUIDPk, Timestamps, Base):
    __tablename__ = "design_packs"

    object_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("objects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    charge_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("platform_charges.id", ondelete="SET NULL"), unique=True
    )
    pack_key: Mapped[str] = mapped_column(String(20), nullable=False)
    title: Mapped[str] = mapped_column(String(100), nullable=False)
    price_minor: Mapped[int] = mapped_column(Integer, nullable=False)
    variants: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    images: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    revisions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    videos: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # pending — ждём оплату; paid — добавлено к лимитам; failed; refunded — вычтено обратно.
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="pending", index=True)
    bought_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)


class DesignRevision(UUIDPk, Timestamps, Base):
    __tablename__ = "design_revisions"

    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("design_projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Вариант (стиль), который правили, и версия отделки на момент правки.
    style: Mapped[str] = mapped_column(String(20), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    # Одна комната или весь вариант (None).
    room_key: Mapped[str | None] = mapped_column(String(20))
    # Что поменять — уже очищено от телефонов, адресов и имён (уходит в нейросеть).
    text: Mapped[str] = mapped_column(Text, nullable=False)
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
