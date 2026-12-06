"""Партнёрская программа: привязка клиента к партнёру, начисления и защита от накруток.

Правила:

* У клиента может быть только один партнёр, и привязать можно только нового клиента:
  при регистрации по ссылке или кодом в первые дни (``code_days``), пока он ничего не оплатил.
* Себя пригласить нельзя; нельзя пригласить коллегу из своей организации; взаимные
  приглашения отклоняются. Если клиент зарегистрировался с того же IP, что и партнёр,
  привязка помечается для проверки, и начисления ждут решения администратора.
* Начисляем только с оплат услуг платформы (``platform_charges``), которые сделал сам
  клиент, и только в течение срока программы. Деньги за ремонт не участвуют никогда.
* Возврат клиенту отменяет начисление; если оно уже выплачено — следующая выплата
  уменьшается на эту сумму (удержание).
"""

import re
import secrets
import uuid
from datetime import datetime, timedelta
from decimal import ROUND_DOWN, Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit
from app.core.security import utcnow
from app.models import (
    DeviceSession,
    OrgMember,
    Partner,
    PartnerReferral,
    PartnerReward,
    PlatformCharge,
    SupervisionPlan,
    User,
)
from app.modules.nadzor import tariffs as T
from app.modules.notifications import service as notes
from app.modules.partners import config as C

CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # без 0/O и 1/I: код диктуют голосом
CODE_RE = re.compile(r"^[A-Z0-9]{4,20}$")
BUILDER_PROMO = "builder_first"


def normalize_code(raw: str | None) -> str | None:
    if not raw:
        return None
    code = re.sub(r"[\s\-]", "", raw).upper()
    return code if CODE_RE.match(code) else None


async def new_code(db: AsyncSession) -> str:
    while True:
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(7))
        if not await db.scalar(select(Partner.id).where(Partner.code == code)):
            return code


def reward_window(months: int) -> timedelta:
    return timedelta(days=round(months * 365 / 12))


def money_minor(amount: int, rate: Decimal) -> int:
    return int((Decimal(amount) * rate / 100).to_integral_value(rounding=ROUND_DOWN))


def mask_client(user: User) -> str:
    """Партнёр видит клиента без лишних персональных данных: «Иван П. · +7 *** ***-**-01»."""
    name = ""
    if user.full_name:
        parts = user.full_name.split()
        name = parts[0] + (f" {parts[1][0]}." if len(parts) > 1 else "")
    tail = user.phone[-2:] if user.phone else "**"
    phone = f"{user.phone[:2]} *** ***-**-{tail}" if user.phone else ""
    return f"{name} · {phone}" if name else phone


class BindRefused(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


REFUSALS = {
    "disabled": "Партнёрская программа сейчас не принимает новых клиентов",
    "not-found": "Код партнёра не найден",
    "self": "Нельзя пригласить самого себя",
    "already": "Вы уже привязаны к партнёру",
    "same-org": "Партнёр и клиент работают в одной организации",
    "mutual": "Партнёр сам пришёл по вашей ссылке",
    "too-late": "Код партнёра можно ввести только в первые дни после регистрации",
    "has-payments": "Код партнёра нужно ввести до первой оплаты",
}


async def bind(
    db: AsyncSession,
    client: User,
    raw_code: str | None,
    *,
    source: str,
    ip: str | None,
    utm: dict[str, Any] | None = None,
    actor_id: uuid.UUID | None = None,
    check_window: bool = False,
) -> PartnerReferral:
    """Привязывает клиента к партнёру по коду. Отказ — ``BindRefused`` с причиной."""
    cfg = await C.load(db)
    if not cfg.enabled:
        raise BindRefused("disabled")
    code = normalize_code(raw_code)
    partner = (
        (await db.execute(select(Partner).where(Partner.code == code))).scalar_one_or_none()
        if code
        else None
    )
    if partner is None or partner.status != "active":
        raise BindRefused("not-found")
    if partner.user_id == client.id:
        raise BindRefused("self")
    if await db.scalar(select(PartnerReferral.id).where(PartnerReferral.client_id == client.id)):
        raise BindRefused("already")
    if check_window:
        if client.created_at < utcnow() - timedelta(days=cfg.code_days):
            raise BindRefused("too-late")
        paid = await db.scalar(
            select(PlatformCharge.id)
            .where(PlatformCharge.payer_id == client.id, PlatformCharge.status == "paid")
            .limit(1)
        )
        if paid:
            raise BindRefused("has-payments")
    # Взаимное приглашение: партнёр сам пришёл по ссылке этого клиента.
    mutual = await db.scalar(
        select(PartnerReferral.id)
        .join(Partner, Partner.id == PartnerReferral.partner_id)
        .where(PartnerReferral.client_id == partner.user_id, Partner.user_id == client.id)
    )
    if mutual:
        raise BindRefused("mutual")
    shared = await db.scalar(
        select(func.count())
        .select_from(OrgMember)
        .where(
            OrgMember.user_id == client.id,
            OrgMember.org_id.in_(
                select(OrgMember.org_id).where(OrgMember.user_id == partner.user_id)
            ),
        )
    )
    if shared:
        raise BindRefused("same-org")

    flag_reason = None
    if ip and source != "admin":
        same_ip = ip == (str(partner.offer_accepted_ip) if partner.offer_accepted_ip else None)
        if not same_ip:
            same_ip = bool(
                await db.scalar(
                    select(DeviceSession.id)
                    .where(
                        DeviceSession.user_id == partner.user_id,
                        DeviceSession.ip == ip,
                        DeviceSession.created_at > utcnow() - timedelta(days=90),
                    )
                    .limit(1)
                )
            )
        if same_ip:
            flag_reason = "Клиент зарегистрировался с того же IP-адреса, что и партнёр"

    months = partner.months or cfg.months
    referral = PartnerReferral(
        partner_id=partner.id,
        client_id=client.id,
        source=source,
        utm=utm or None,
        ip=ip,
        reward_until=utcnow() + reward_window(months),
        status="active",
        flagged=flag_reason is not None,
        flag_reason=flag_reason,
    )
    db.add(referral)
    await db.flush()
    audit(
        db,
        entity_type="partner_referral",
        entity_id=referral.id,
        action="partner.client_bound",
        actor_id=actor_id or client.id,
        ip=ip,
        new={
            "partner_id": str(partner.id),
            "code": partner.code,
            "source": source,
            "flagged": referral.flagged,
        },
    )
    return referral


async def accrue(db: AsyncSession, charge: PlatformCharge) -> PartnerReward | None:
    """Начисление за оплату услуги платформы. Вызывается, когда банк подтвердил оплату."""
    referral = (
        await db.execute(
            select(PartnerReferral).where(
                PartnerReferral.client_id == charge.payer_id,
                PartnerReferral.status == "active",
            )
        )
    ).scalar_one_or_none()
    if referral is None:
        return None
    paid_at = charge.paid_at or utcnow()
    if paid_at > referral.reward_until:
        return None
    partner = await db.get(Partner, referral.partner_id)
    if partner is None or partner.status != "active" or partner.user_id == charge.payer_id:
        return None
    exists = await db.scalar(
        select(PartnerReward.id).where(
            PartnerReward.charge_id == charge.id, PartnerReward.kind == "accrual"
        )
    )
    if exists:
        return None
    cfg = await C.load(db)
    rate = partner.rate_pct if partner.rate_pct is not None else cfg.rate_pct
    amount = money_minor(charge.amount_minor, rate)
    if amount <= 0:
        return None
    reward = PartnerReward(
        partner_id=partner.id,
        referral_id=referral.id,
        charge_id=charge.id,
        kind="accrual",
        currency=charge.currency,
        base_minor=charge.amount_minor,
        rate_pct=rate,
        amount_minor=amount,
        status="pending",
        available_at=paid_at + timedelta(days=cfg.hold_days),
    )
    db.add(reward)
    await db.flush()
    audit(
        db,
        entity_type="partner_reward",
        entity_id=reward.id,
        action="partner.reward_accrued",
        actor_id=None,
        is_system=True,
        new={"amount_minor": amount, "currency": charge.currency, "charge_id": str(charge.id)},
    )
    notes.notify(
        db,
        [partner.user_id],
        "partner_reward",
        amount=_money_text(amount, charge.currency),
        url=notes.url("/partner"),
    )
    return reward


async def reverse(db: AsyncSession, charge: PlatformCharge, reason: str) -> None:
    """Клиенту вернули деньги: начисление отменяем, а выплаченное удерживаем из следующей
    выплаты."""
    reward = (
        await db.execute(
            select(PartnerReward)
            .where(PartnerReward.charge_id == charge.id, PartnerReward.kind == "accrual")
            .with_for_update()
        )
    ).scalar_one_or_none()
    if reward is None or reward.status == "cancelled":
        return
    if reward.status == "paid":
        if await db.scalar(
            select(PartnerReward.id).where(
                PartnerReward.charge_id == charge.id, PartnerReward.kind == "clawback"
            )
        ):
            return
        clawback = PartnerReward(
            partner_id=reward.partner_id,
            referral_id=reward.referral_id,
            charge_id=charge.id,
            kind="clawback",
            currency=reward.currency,
            base_minor=-reward.base_minor,
            rate_pct=reward.rate_pct,
            amount_minor=-reward.amount_minor,
            status="approved",
            available_at=utcnow(),
            approved_at=utcnow(),
            cancel_reason=reason,
        )
        db.add(clawback)
        await db.flush()
        entity_id, action = clawback.id, "partner.reward_clawback"
    else:
        reward.status = "cancelled"
        reward.cancel_reason = reason
        entity_id, action = reward.id, "partner.reward_cancelled"
    audit(
        db,
        entity_type="partner_reward",
        entity_id=entity_id,
        action=action,
        actor_id=None,
        is_system=True,
        new={"reason": reason, "charge_id": str(charge.id)},
    )


def can_approve(reward: PartnerReward, referral: PartnerReferral, now: datetime) -> bool:
    return (
        reward.status == "pending"
        and reward.available_at <= now
        and referral.status == "active"
        and not referral.flagged
    )


def _money_text(minor: int, currency: str) -> str:
    exp = T.CURRENCY_EXPONENT.get(currency, 2)
    major = Decimal(minor) / (10**exp)
    whole = f"{int(major):,}".replace(",", " ")
    sign = {"RUB": "₽", "KZT": "₸", "UZS": "сум", "AED": "AED", "USD": "$", "EUR": "€"}
    return f"{whole} {sign.get(currency, currency)}"


# ---------- акция для строителей ----------


async def builder_promo_available(
    db: AsyncSession, org_id: uuid.UUID | None, object_id: uuid.UUID
) -> bool:
    """«Свой объект» бесплатно на первый объект — для первых N организаций строителей."""
    if org_id is None:
        return False
    cfg = await C.load(db)
    if not cfg.builder_first_free or cfg.builder_first_free_limit <= 0:
        return False
    from app.models import RepairObject

    others = (
        select(SupervisionPlan.id)
        .join(RepairObject, RepairObject.id == SupervisionPlan.object_id)
        .where(
            RepairObject.contractor_org_id == org_id,
            SupervisionPlan.object_id != object_id,
            SupervisionPlan.tariff.in_(T.BUILDER_TARIFFS),
        )
    )
    # Уже был свой объект — по акции или оплаченный.
    if await db.scalar(
        others.where(
            (SupervisionPlan.promo == BUILDER_PROMO) | (SupervisionPlan.paid_minor > 0)
        ).limit(1)
    ):
        return False
    used = await db.scalar(
        select(func.count(func.distinct(RepairObject.contractor_org_id)))
        .select_from(SupervisionPlan)
        .join(RepairObject, RepairObject.id == SupervisionPlan.object_id)
        .where(SupervisionPlan.promo == BUILDER_PROMO, SupervisionPlan.object_id != object_id)
    )
    return (used or 0) < cfg.builder_first_free_limit
