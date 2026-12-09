"""Вторая модель работы — «Надзор + CRM».

Заказчик и подрядчик рассчитываются за работы напрямую, платформа деньги за работы не
проводит. Платформа получает:

* плату заказчика за надзор (тариф Старт / Стандарт / Люкс, за м², разово или помесячно);
* подписку подрядчика на CRM (Бригада / Компания / Про, помесячно).

Модель международная: у каждой страны своя валюта, НДС и цены (``app/modules/nadzor/tariffs.py``).
Суммы храним в минимальных единицах валюты (копейки, тиыны, филсы) — ``*_minor``.
"""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Integer, Numeric, String
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk


class SupervisionPlan(UUIDPk, Timestamps, Base):
    """Тариф надзора по объекту. Цена фиксируется при выборе и дальше не меняется,
    даже если администратор поменяет тарифы."""

    __tablename__ = "supervision_plans"

    object_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("objects.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    country: Mapped[str] = mapped_column(String(2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    tariff: Mapped[str] = mapped_column(String(10), nullable=False)  # start | standard | lux
    billing: Mapped[str] = mapped_column(String(10), nullable=False)  # once | monthly
    area_m2: Mapped[Decimal] = mapped_column(Numeric(8, 2), nullable=False)
    price_m2_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    months: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    total_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    installment_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    paid_minor: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)
    visits_included: Mapped[int] = mapped_column(Integer, nullable=False)
    cameras: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # new — выбран, не оплачен; active — оплачен первый платёж; paid — оплачен полностью;
    # cancelled — отменён до оплаты.
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="new")
    offer_version: Mapped[str] = mapped_column(String(20), nullable=False)
    offer_accepted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    offer_accepted_ip: Mapped[str | None] = mapped_column(INET)
    # Акция, по которой тариф бесплатный: builder_first — первый объект строителя.
    promo: Mapped[str | None] = mapped_column(String(20))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))


class CrmSubscription(UUIDPk, Timestamps, Base):
    """Подписка подрядчика на CRM платформы. Одна на организацию."""

    __tablename__ = "crm_subscriptions"

    org_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    plan: Mapped[str] = mapped_column(String(10), nullable=False)  # crew | company | pro
    country: Mapped[str] = mapped_column(String(2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    price_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # trial — пробный период; active — оплачено до paid_until; expired — не продлена.
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="trial")
    paid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    offer_version: Mapped[str] = mapped_column(String(20), nullable=False)
    offer_accepted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    offer_accepted_ip: Mapped[str | None] = mapped_column(INET)


class PlatformCharge(UUIDPk, Timestamps, Base):
    """Оплата услуги платформы обычным эквайрингом (не безопасная сделка): надзор, CRM,
    выезды приёмщика или пакет дизайна (kind = design, см. design_packs).
    Деньги сразу поступают платформе — это её выручка, а не деньги за работы."""

    __tablename__ = "platform_charges"
    __table_args__ = (CheckConstraint("amount_minor > 0", name="amount_positive"),)

    kind: Mapped[str] = mapped_column(String(15), nullable=False)  # supervision|crm|visits|design
    supervision_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("supervision_plans.id", ondelete="CASCADE"), index=True
    )
    subscription_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("crm_subscriptions.id", ondelete="CASCADE"), index=True
    )
    object_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("objects.id"), index=True)
    org_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("organizations.id"), index=True)
    payer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), nullable=False)
    amount_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # kind = visits: сколько выездов приёмщика добавится к объекту после оплаты.
    visits: Mapped[int | None] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    purpose: Mapped[str] = mapped_column(String(300), nullable=False)
    # Номер платежа: взнос рассрочки надзора или оплачиваемый месяц CRM (с 1).
    period: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    # pending — ждём оплату; paid; failed; refunded.
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="pending")
    bank_op_id: Mapped[str | None] = mapped_column(String(100))
    pay_url: Mapped[str | None] = mapped_column(String(1000))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    bank_payload: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
