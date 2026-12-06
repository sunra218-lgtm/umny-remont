"""Маркетплейс подрядчиков: профили с портфолио, заявки заказчиков, отклики, отзывы.

Работает рядом с подбором подрядчика платформой: на каждом объекте выбран один режим
(``RepairObject.match_mode``), чтобы в пилоте сравнить, какой лучше.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk


class ContractorProfile(UUIDPk, Timestamps, Base):
    """Витрина исполнителя-организации: компания, бригада, мастер, архитектор, инженер и др."""

    __tablename__ = "contractor_profiles"

    org_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), unique=True, nullable=False
    )
    # Вид исполнителя — ключ из app.domain.market.KINDS.
    kind: Mapped[str] = mapped_column(
        String(12), nullable=False, default="company", server_default="company"
    )
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    about: Mapped[str | None] = mapped_column(Text)
    city: Mapped[str | None] = mapped_column(String(100))
    # Виды работ — ключи из app.domain.market.WORK_TYPES (этапы ремонта и смежные работы).
    specializations: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    team_size: Mapped[int | None] = mapped_column(SmallInteger)
    since_year: Mapped[int | None] = mapped_column(SmallInteger)
    # Цена работ за м² «от» (ремонт под ключ, без материалов) — витрина маркетплейса.
    # Точная цена — по прайсу работ (catalog/pricelists) и смете объекта.
    price_m2_kop: Mapped[int | None] = mapped_column(BigInteger)
    # Берёт ли заявки с маркетплейса.
    accepts_tasks: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true"
    )


class PortfolioWork(UUIDPk, Timestamps, Base):
    """Выполненная работа в портфолио: объект с фото, площадью, сроком и бюджетом."""

    __tablename__ = "portfolio_works"

    org_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    city: Mapped[str | None] = mapped_column(String(100))
    area_m2: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    days: Mapped[int | None] = mapped_column(SmallInteger)
    budget_kop: Mapped[int | None] = mapped_column(BigInteger)
    year: Mapped[int | None] = mapped_column(SmallInteger)
    work_types: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    # Работа сделана через платформу — цифры подтверждены объектом, а не со слов исполнителя.
    object_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("objects.id"))


class PortfolioPhoto(UUIDPk, Base):
    __tablename__ = "portfolio_photos"

    org_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Фото конкретной работы; без работы — общее фото в портфолио.
    work_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("portfolio_works.id", ondelete="CASCADE"), index=True
    )
    storage_key: Mapped[str] = mapped_column(String(300), nullable=False)
    content_type: Mapped[str] = mapped_column(String(50), nullable=False)
    caption: Mapped[str | None] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class MarketTask(UUIDPk, Timestamps, Base):
    """Заказ на маркетплейсе: исполнители видят его без точного адреса и откликаются.

    На объекте может быть несколько заказов разных категорий (ремонт, дизайн, архитектура,
    отдельные работы), но открытый заказ одной категории — только один.
    """

    __tablename__ = "market_tasks"
    __table_args__ = (
        Index(
            "uq_market_task_open",
            "object_id",
            "category",
            unique=True,
            postgresql_where="status = 'open'",
        ),
    )

    object_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("objects.id"), nullable=False, index=True
    )
    # Ключ из app.domain.market.ORDER_CATEGORIES.
    category: Mapped[str] = mapped_column(
        String(12), nullable=False, default="repair", server_default="repair"
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    # Район без дома и квартиры — точный адрес подрядчик увидит, когда его выберут.
    area_hint: Mapped[str] = mapped_column(String(100), nullable=False)
    work_types: Mapped[list[str]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    budget_kop: Mapped[int | None] = mapped_column(BigInteger)
    desired_start: Mapped[date | None] = mapped_column(Date)
    bids_until: Mapped[date | None] = mapped_column(Date)
    # open → awarded → done (отдельные заказы, когда работа сдана) | open → closed
    status: Mapped[str] = mapped_column(
        String(10), nullable=False, default="open", server_default="open"
    )
    # Выбранный отклик (без внешнего ключа: отклики ссылаются на заявку).
    awarded_bid_id: Mapped[uuid.UUID | None] = mapped_column(Uuid)
    awarded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class MarketBid(UUIDPk, Timestamps, Base):
    """Отклик исполнителя: цена, срок, когда может начать.

    Откликается организация (org_id) или дизайнер интерьера лично (designer_id).
    """

    __tablename__ = "market_bids"
    __table_args__ = (
        UniqueConstraint("task_id", "org_id", name="uq_market_bid_org"),
        UniqueConstraint("task_id", "designer_id", name="uq_market_bid_designer"),
        CheckConstraint("num_nonnulls(org_id, designer_id) = 1", name="bid_one_bidder"),
    )

    task_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("market_tasks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    org_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("organizations.id"))
    designer_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    author_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    price_kop: Mapped[int] = mapped_column(BigInteger, nullable=False)
    days: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    start_date: Mapped[date | None] = mapped_column(Date)
    message: Mapped[str | None] = mapped_column(Text)
    # submitted → accepted | rejected | withdrawn
    status: Mapped[str] = mapped_column(
        String(10), nullable=False, default="submitted", server_default="submitted"
    )


class ContractorReview(UUIDPk, Base):
    """Отзыв заказчика об исполнителе: после ремонта, после замены или после отдельного заказа."""

    __tablename__ = "contractor_reviews"
    __table_args__ = (
        UniqueConstraint("object_id", "author_id", "org_id", name="uq_review_object_author_org"),
    )

    org_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id"), nullable=False, index=True
    )
    object_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("objects.id"), nullable=False)
    author_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    task_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("market_tasks.id"))
    rating: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    text: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ContractorChange(UUIDPk, Base):
    """Замена подрядчика на объекте: «в системе всегда есть выбор».

    Принятые и оплаченные этапы остаются за прежним подрядчиком. Неоплаченные этапы
    возвращаются в «готов к работе», деньги заказчика остаются в резерве банка и дождутся
    нового подрядчика.
    """

    __tablename__ = "contractor_changes"

    object_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("objects.id"), nullable=False, index=True
    )
    old_org_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), nullable=False)
    new_org_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("organizations.id"))
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    # Как ищем нового: platform — подберёт платформа, market — заказчик по откликам.
    mode: Mapped[str] = mapped_column(String(10), nullable=False)
    # Этапы, которые вернулись в работу: [{"id", "title", "from"}].
    stages_reset: Mapped[list[dict[str, str]]] = mapped_column(
        JSONB, nullable=False, default=list, server_default="[]"
    )
    created_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    replaced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
