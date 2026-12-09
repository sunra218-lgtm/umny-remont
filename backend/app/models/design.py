"""Умный дизайн-проект квартиры: стиль, план БТИ, комнаты, подобранная отделка, картинки."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk


class DesignMaterial(UUIDPk, Timestamps, Base):
    """Отделочный материал из каталога платформы (его же закупает консьерж)."""

    __tablename__ = "design_materials"

    sku: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    # laminate, parquet, porcelain, wall_tile, paint, stretch, door, plinth, light, sanitary
    kind: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    brand: Mapped[str | None] = mapped_column(String(100))
    styles: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    color: Mapped[str] = mapped_column(String(7), nullable=False, default="#CCCCCC")
    # Рисунок для картинки: plank, herringbone, tile60, tile120, tile30, brick, paint, door…
    pattern: Mapped[str] = mapped_column(String(20), nullable=False, default="none")
    unit: Mapped[str] = mapped_column(String(10), nullable=False)
    price_kop: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # Расход единиц на базу (м² пола, м² стен …) и размер упаковки в единицах.
    rate: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    pack_size: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    pack_title: Mapped[str | None] = mapped_column(String(50))
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    # Откуда позиция: platform — наш каталог, иначе код магазина из StoreFeed.
    source: Mapped[str] = mapped_column(
        String(40), nullable=False, default="platform", server_default="platform", index=True
    )
    store_title: Mapped[str | None] = mapped_column(String(100))
    url: Mapped[str | None] = mapped_column(String(500))
    image_url: Mapped[str | None] = mapped_column(String(500))
    in_stock: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    price_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Карточка товара для заказчика: артикул магазина, характеристики, описание, все фото.
    vendor_code: Mapped[str | None] = mapped_column(String(100))
    description: Mapped[str | None] = mapped_column(Text)
    specs: Mapped[dict[str, str]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )
    images: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )


class StoreFeed(UUIDPk, Timestamps, Base):
    """Каталог строительного магазина: фид YML или файл Excel/CSV с товарами и ценами."""

    __tablename__ = "store_feeds"

    code: Mapped[str] = mapped_column(String(30), unique=True, nullable=False)
    title: Mapped[str] = mapped_column(String(100), nullable=False)
    # Адрес фида (https). Без адреса каталог обновляют загрузкой файла.
    url: Mapped[str | None] = mapped_column(String(500))
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # {added, updated, hidden, skipped, problems: [...]} или {error}
    last_result: Mapped[dict[str, Any] | None] = mapped_column(JSONB)


class DesignProject(UUIDPk, Timestamps, Base):
    __tablename__ = "design_projects"

    object_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("objects.id"), unique=True, nullable=False
    )
    style: Mapped[str] = mapped_column(String(20), nullable=False)
    plan_key: Mapped[str | None] = mapped_column(String(300))
    plan_type: Mapped[str | None] = mapped_column(String(50))
    # Что удалось прочитать с плана (экспликация помещений).
    plan_text: Mapped[str | None] = mapped_column(Text)
    # [{key, name, type, area, height, perimeter, doors, windows}]
    rooms: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    # {room_key: {slot: material_id}}
    selections: Mapped[dict[str, dict[str, str]]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )
    # Слоты, которые заказчик поменял сам: при смене стиля их не трогаем.
    pinned: Mapped[dict[str, list[str]]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )
    # Системы безопасности, которые заказчик добавил в ремонт: leak, smoke, alarm, cctv, lock…
    security: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    # Что заказчик утвердил: {room_key: {slot: material_id}}. Позиция утверждена, пока в ней
    # тот же товар: замена товара снимает утверждение сама.
    approved: Mapped[dict[str, dict[str, str]]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )
    # Двери по комнатам: {room_key: {width: 80, side: left|right|None, extension: bool}}.
    door_opts: Mapped[dict[str, dict[str, Any]]] = mapped_column(
        JSONB, nullable=False, default=dict, server_default="{}"
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1, server_default="1")
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    # Ролик от внешнего контент-завода (когда подключат).
    video_status: Mapped[str | None] = mapped_column(String(20))
    video_url: Mapped[str | None] = mapped_column(String(500))
    video_job_id: Mapped[str | None] = mapped_column(String(100))
    video_requested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Дизайн утверждён (в «Ремонте с душой» — после сдачи дизайнером и приёмки заказчиком).
    finalized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finalized_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    # Бригада, по чьему прайсу считаются работы (пока подрядчик объекта не выбран).
    pricing_org_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("organizations.id"))
    # Что собрано из дизайна: смета и корзина материалов, и по какой версии дизайна.
    handoff_version: Mapped[int | None] = mapped_column(Integer)
    handoff_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    handoff_org_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("organizations.id"))
    estimate_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("estimates.id"))
    order_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("purchase_orders.id"))


class DesignRender(UUIDPk, Timestamps, Base):
    """Картинка комнаты от нейросети (OpenAI, Flux или YandexART), если она включена."""

    __tablename__ = "design_renders"

    project_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("design_projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    room_key: Mapped[str] = mapped_column(String(20), nullable=False)
    # Ракурс: main — общий вид, window/door/corner/detail — дополнительные по желанию клиента.
    view: Mapped[str] = mapped_column(
        String(10), nullable=False, default="main", server_default="main"
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    # Стиль, в котором нарисована картинка: разные стили — разные варианты дизайна по тарифу.
    style: Mapped[str | None] = mapped_column(String(20))
    # Картинка нарисована по правке клиента (раунд правки) — лимит картинок она не тратит.
    revision_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("design_revisions.id", ondelete="SET NULL"), index=True
    )
    # queued → running → done | failed
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="queued")
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    operation_id: Mapped[str | None] = mapped_column(String(100))
    storage_key: Mapped[str | None] = mapped_column(String(300))
    error: Mapped[str | None] = mapped_column(String(300))
    # Нарисовано по фото выбранных товаров (а не только по текстовому описанию).
    by_photo: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false"
    )


class MiraMessage(UUIDPk, Base):
    """Разговор с Мирой по объекту: у каждого участника свой, хранится уже очищенным от
    телефонов, почты и адресов — чтобы Мира помнила разговор и после перезагрузки страницы."""

    __tablename__ = "mira_messages"

    object_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("objects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(10), nullable=False)  # user | assistant
    text: Mapped[str] = mapped_column(Text, nullable=False)
    by: Mapped[str | None] = mapped_column(String(20))  # кто ответил: tunnel, yandexgpt, rules…
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
