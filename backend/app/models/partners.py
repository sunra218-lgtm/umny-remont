"""Партнёрская программа: кто привёл клиента, сколько ему начислено и что выплачено.

Вознаграждение считается только с оплат услуг самой платформы (``platform_charges``:
тарифы «Контроль», «Проект + Контроль», «Свой объект», надзор, приёмщик, CRM) и никогда —
с денег за ремонт, которые идут напрямую или через безопасную сделку.
Суммы — в минимальных единицах валюты (копейки), как в ``platform_charges``.
"""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    false,
)
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, Timestamps, UUIDPk


class Partner(UUIDPk, Timestamps, Base):
    """Участник партнёрской программы. Им может стать любой пользователь."""

    __tablename__ = "partners"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    # Код в ссылке и для ручного ввода: только заглавные латинские буквы и цифры.
    code: Mapped[str] = mapped_column(String(20), nullable=False, unique=True)
    # realtor | builder | designer | other
    kind: Mapped[str] = mapped_column(String(15), nullable=False, default="other")
    # active — ссылка работает; blocked — новые клиенты и начисления не принимаются.
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="active")
    # Индивидуальные условия; пусто — общие из настроек программы.
    rate_pct: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    months: Mapped[int | None] = mapped_column()
    admin_note: Mapped[str | None] = mapped_column(Text)
    offer_version: Mapped[str] = mapped_column(String(20), nullable=False)
    offer_accepted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    offer_accepted_ip: Mapped[str | None] = mapped_column(INET)
    # Реквизиты для выплат (самозанятый, ИП или компания) и согласие на их обработку.
    payee_type: Mapped[str | None] = mapped_column(String(15))  # self_employed | ip | company
    payee_name: Mapped[str | None] = mapped_column(String(300))
    payee_inn: Mapped[str | None] = mapped_column(String(12))
    bank_name: Mapped[str | None] = mapped_column(String(200))
    bank_bik: Mapped[str | None] = mapped_column(String(9))
    bank_account: Mapped[str | None] = mapped_column(String(20))
    payout_email: Mapped[str | None] = mapped_column(String(254))
    payout_consent_version: Mapped[str | None] = mapped_column(String(20))
    payout_consent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    payout_consent_ip: Mapped[str | None] = mapped_column(INET)


class PartnerReferral(UUIDPk, Timestamps, Base):
    """Клиент, которого привёл партнёр. У клиента может быть только один партнёр."""

    __tablename__ = "partner_referrals"

    partner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("partners.id", ondelete="CASCADE"), nullable=False, index=True
    )
    client_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    # link — пришёл по ссылке и зарегистрировался; code — ввёл код в кабинете;
    # admin — привязал администратор.
    source: Mapped[str] = mapped_column(String(10), nullable=False)
    utm: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    ip: Mapped[str | None] = mapped_column(INET)
    # До этой даты оплаты клиента приносят партнёру вознаграждение.
    reward_until: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # active — считается; rejected — отклонён администратором (начисления отменены).
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="active")
    # Подозрение на накрутку (тот же IP, что у партнёра): начисления ждут проверки.
    flagged: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=false()
    )
    flag_reason: Mapped[str | None] = mapped_column(String(300))
    reviewed_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class PartnerReward(UUIDPk, Timestamps, Base):
    """Начисление партнёру за одну оплату клиента. Отрицательная сумма — удержание после
    возврата денег клиенту, если начисление уже выплачено."""

    __tablename__ = "partner_rewards"
    __table_args__ = (UniqueConstraint("charge_id", "kind"),)

    partner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("partners.id", ondelete="CASCADE"), nullable=False, index=True
    )
    referral_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("partner_referrals.id", ondelete="CASCADE"), nullable=False, index=True
    )
    charge_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("platform_charges.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(String(10), nullable=False, default="accrual")  # | clawback
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    base_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    rate_pct: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False)
    amount_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # pending — ждёт окончания срока на возврат или проверки; approved — к выплате;
    # paid — выплачено; cancelled — отменено (возврат клиенту, отклонение).
    status: Mapped[str] = mapped_column(String(10), nullable=False, default="pending", index=True)
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    payout_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("partner_payouts.id"), index=True
    )
    cancel_reason: Mapped[str | None] = mapped_column(String(300))


class PartnerPayout(UUIDPk, Timestamps, Base):
    """Выплата партнёру. Деньги переводит администратор сам и отмечает это здесь."""

    __tablename__ = "partner_payouts"

    partner_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("partners.id", ondelete="CASCADE"), nullable=False, index=True
    )
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    amount_minor: Mapped[int] = mapped_column(BigInteger, nullable=False)
    paid_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    paid_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    # Номер платёжного поручения или перевода.
    reference: Mapped[str | None] = mapped_column(String(200))
    # Чек самозанятого (номер или ссылка из «Мой налог»).
    receipt: Mapped[str | None] = mapped_column(String(500))
    note: Mapped[str | None] = mapped_column(Text)
    # Реквизиты на момент выплаты: чтобы история не менялась, если партнёр их обновит.
    payee_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
