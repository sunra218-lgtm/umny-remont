"""«Заезжай и живи»: партнёры по категориям, комплект квартиры по комнатам и картинки
комнат с мебелью. Справочники — ``app/domain/movein.py``."""

import uuid
from datetime import datetime

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk


class HomePartner(UUIDPk, Timestamps, Base):
    """Магазин или фабрика: кухни, мебель, шкафы, техника, текстиль, декор."""

    __tablename__ = "home_partners"

    name: Mapped[str] = mapped_column(String(100), nullable=False)
    # Категории из CATEGORIES: в каких позициях комплекта предлагаем этого партнёра.
    categories: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    site_url: Mapped[str | None] = mapped_column(String(500))
    # Партнёрская ссылка; {q} заменяется названием позиции (поиск на сайте партнёра).
    link_template: Mapped[str] = mapped_column(String(1000), nullable=False)
    # Маркировка рекламы: «Реклама. ООО …, ИНН …, erid: …». Показывается рядом со ссылкой.
    ad_label: Mapped[str | None] = mapped_column(String(300))
    # Что получает клиент (скидка, бесплатная доставка) — видно заказчику.
    perk: Mapped[str | None] = mapped_column(String(200))
    # Служебное: комиссия партнёрской программы, контакты, условия. Видно только админу.
    note: Mapped[str | None] = mapped_column(Text)
    # Чем меньше, тем выше в списке партнёров категории.
    sort: Mapped[int] = mapped_column(Integer, nullable=False, default=100, server_default="100")
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )


class MoveinKit(UUIDPk, Timestamps, Base):
    """Комплект «Заезжай и живи» по объекту: один на объект."""

    __tablename__ = "movein_kits"

    object_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("objects.id"), unique=True, nullable=False
    )
    tier: Mapped[str] = mapped_column(String(10), nullable=False, default="comfort")
    # Когда показали предложение после приёмки последнего этапа (и отправили СМС).
    offered_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Комплект передан менеджеру: заказ мебели по пути «Люкс».
    furniture_order_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("furniture_orders.id"))
    handed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))


class MoveinItem(UUIDPk, Timestamps, Base):
    __tablename__ = "movein_items"

    kit_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("movein_kits.id", ondelete="CASCADE"), nullable=False, index=True
    )
    room_key: Mapped[str] = mapped_column(String(20), nullable=False)
    room_name: Mapped[str] = mapped_column(String(60), nullable=False)
    room_type: Mapped[str] = mapped_column(String(20), nullable=False)
    category: Mapped[str] = mapped_column(String(20), nullable=False)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    qty: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    price_kop: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    partner_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("home_partners.id"))
    link: Mapped[str | None] = mapped_column(String(1000))
    image_url: Mapped[str | None] = mapped_column(String(500))
    # template — из шаблона, lux — позиция каталога «Люкс», manual — добавили вручную.
    source: Mapped[str] = mapped_column(String(10), nullable=False, default="template")
    lux_item_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("furniture_items.id"))
    # proposed → approved (заказчик берёт) → bought (купил у партнёра или у менеджера).
    state: Mapped[str] = mapped_column(String(10), nullable=False, default="proposed")
    # Рисовать ли на картинке комнаты с мебелью.
    visible: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    clicks: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    sort: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class MoveinRender(UUIDPk, Timestamps, Base):
    """Картинка комнаты с мебелью и декором из комплекта."""

    __tablename__ = "movein_renders"

    kit_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("movein_kits.id", ondelete="CASCADE"), nullable=False, index=True
    )
    room_key: Mapped[str] = mapped_column(String(20), nullable=False)
    # queued → running → done | failed
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="queued")
    # Обезличенное описание комнаты (JSON), как у картинок дизайна, плюс мебель.
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    operation_id: Mapped[str | None] = mapped_column(String(100))
    storage_key: Mapped[str | None] = mapped_column(String(300))
    error: Mapped[str | None] = mapped_column(String(300))
