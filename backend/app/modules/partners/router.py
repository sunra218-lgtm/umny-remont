"""Партнёрская программа: кабинет партнёра и админка.

Партнёр — любой пользователь (риэлтор, строитель, дизайнер, просто знакомый). Он получает
ссылку ``/r/<код>`` и код. Клиент, который зарегистрировался по ссылке или ввёл код, на
``months`` месяцев приносит партнёру ``rate_pct``% от каждой своей оплаты услуг платформы.
Выплаты пока делает администратор вручную и отмечает их в админке.
"""

import uuid
from collections import defaultdict
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import func, select

from app.core.audit import audit
from app.core.deps import Auth, DbSession, PlatformAdmin, client_ip
from app.core.problems import Problem
from app.core.security import utcnow
from app.core.validators import is_valid_account, is_valid_inn, normalize_phone
from app.models import (
    Partner,
    PartnerPayout,
    PartnerReferral,
    PartnerReward,
    PlatformCharge,
    User,
)
from app.modules.partners import config as C
from app.modules.partners import service as S

router = APIRouter(tags=["partners"])

Kind = Literal["realtor", "builder", "designer", "other"]
PayeeType = Literal["self_employed", "ip", "company"]


# ---------- схемы ----------


class ProgramOut(BaseModel):
    enabled: bool
    rate_pct: Decimal
    months: int
    hold_days: int
    cookie_days: int
    code_days: int
    min_payout_rub: int
    realtor_free_objects: int
    builder_first_free: bool
    builder_first_free_limit: int
    builder_first_free_left: int
    offer_version: str
    payout_consent_version: str


class Totals(BaseModel):
    currency: str
    pending_minor: int = 0
    approved_minor: int = 0
    paid_minor: int = 0


class ReferralOut(BaseModel):
    id: uuid.UUID
    client: str
    source: str
    created_at: datetime
    reward_until: datetime
    status: str
    flagged: bool
    paid_minor: dict[str, int]
    reward_minor: dict[str, int]


class RewardOut(BaseModel):
    id: uuid.UUID
    referral_id: uuid.UUID
    client: str
    kind: str
    purpose: str
    currency: str
    base_minor: int
    rate_pct: Decimal
    amount_minor: int
    status: str
    available_at: datetime
    created_at: datetime
    cancel_reason: str | None
    can_approve: bool = False
    flagged: bool = False


class PayoutOut(BaseModel):
    id: uuid.UUID
    currency: str
    amount_minor: int
    paid_at: datetime
    reference: str | None
    receipt: str | None
    note: str | None


class PayoutDetails(BaseModel):
    payee_type: PayeeType | None
    payee_name: str | None
    payee_inn: str | None
    bank_name: str | None
    bank_bik: str | None
    bank_account: str | None
    payout_email: str | None
    consent_at: datetime | None


class PartnerOut(BaseModel):
    id: uuid.UUID
    code: str
    kind: str
    status: str
    rate_pct: Decimal
    months: int
    custom_terms: bool
    offer_accepted_at: datetime
    details: PayoutDetails
    totals: list[Totals]
    clients: int
    paying_clients: int


class PartnerMeOut(BaseModel):
    program: ProgramOut
    partner: PartnerOut | None
    referrals: list[ReferralOut]
    rewards: list[RewardOut]
    payouts: list[PayoutOut]
    # Клиентская сторона: привязан ли я сам к партнёру и могу ли ещё ввести код.
    referred: bool
    can_enter_code: bool


class JoinIn(BaseModel):
    kind: Kind = "other"
    accept_offer: bool


class DetailsIn(BaseModel):
    payee_type: PayeeType
    payee_name: str = Field(min_length=3, max_length=300)
    payee_inn: str = Field(pattern=r"^(\d{10}|\d{12})$")
    bank_name: str | None = Field(default=None, max_length=200)
    bank_bik: str = Field(pattern=r"^\d{9}$")
    bank_account: str = Field(pattern=r"^\d{20}$")
    payout_email: EmailStr | None = None
    accept_pd: bool


class CodeIn(BaseModel):
    code: str = Field(min_length=4, max_length=30)


class CheckOut(BaseModel):
    valid: bool


# ---------- общее ----------


async def _program(db: DbSession, cfg: C.PartnerConfig | None = None) -> ProgramOut:
    from app.models import RepairObject, SupervisionPlan

    cfg = cfg or await C.load(db)
    used = (
        await db.scalar(
            select(func.count(func.distinct(RepairObject.contractor_org_id)))
            .select_from(SupervisionPlan)
            .join(RepairObject, RepairObject.id == SupervisionPlan.object_id)
            .where(SupervisionPlan.promo == S.BUILDER_PROMO)
        )
        or 0
    )
    return ProgramOut(
        **cfg.model_dump(),
        builder_first_free_left=max(0, cfg.builder_first_free_limit - used),
        offer_version=C.OFFER_VERSION,
        payout_consent_version=C.PAYOUT_CONSENT_VERSION,
    )


def _details(p: Partner) -> PayoutDetails:
    return PayoutDetails(
        payee_type=p.payee_type,  # type: ignore[arg-type]
        payee_name=p.payee_name,
        payee_inn=p.payee_inn,
        bank_name=p.bank_name,
        bank_bik=p.bank_bik,
        bank_account=p.bank_account,
        payout_email=p.payout_email,
        consent_at=p.payout_consent_at,
    )


def _totals(rewards: list[PartnerReward]) -> list[Totals]:
    by: dict[str, Totals] = {}
    for r in rewards:
        t = by.setdefault(r.currency, Totals(currency=r.currency))
        if r.status == "pending":
            t.pending_minor += r.amount_minor
        elif r.status == "approved":
            t.approved_minor += r.amount_minor
        elif r.status == "paid":
            t.paid_minor += r.amount_minor
    return list(by.values())


async def _partner_data(
    db: DbSession, partner: Partner, *, admin: bool = False
) -> tuple[PartnerOut, list[ReferralOut], list[RewardOut], list[PayoutOut]]:
    cfg = await C.load(db)
    now = utcnow()
    refs = list(
        (
            await db.execute(
                select(PartnerReferral, User)
                .join(User, User.id == PartnerReferral.client_id)
                .where(PartnerReferral.partner_id == partner.id)
                .order_by(PartnerReferral.created_at.desc())
            )
        ).all()
    )
    rewards = list(
        (
            await db.execute(
                select(PartnerReward, PlatformCharge.purpose)
                .join(PlatformCharge, PlatformCharge.id == PartnerReward.charge_id)
                .where(PartnerReward.partner_id == partner.id)
                .order_by(PartnerReward.created_at.desc())
            )
        ).all()
    )
    ref_by_id = {r.id: (r, u) for r, u in refs}

    def client_label(u: User) -> str:
        if admin:
            return f"{u.full_name or 'Без имени'} · {u.phone}"
        return S.mask_client(u)

    paid: dict[uuid.UUID, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    earned: dict[uuid.UUID, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for rw, _ in rewards:
        if rw.kind == "accrual" and rw.status != "cancelled":
            paid[rw.referral_id][rw.currency] += rw.base_minor
        if rw.status != "cancelled":
            earned[rw.referral_id][rw.currency] += rw.amount_minor
    payouts = (
        (
            await db.execute(
                select(PartnerPayout)
                .where(PartnerPayout.partner_id == partner.id)
                .order_by(PartnerPayout.paid_at.desc())
            )
        )
        .scalars()
        .all()
    )
    out = PartnerOut(
        id=partner.id,
        code=partner.code,
        kind=partner.kind,
        status=partner.status,
        rate_pct=partner.rate_pct if partner.rate_pct is not None else cfg.rate_pct,
        months=partner.months or cfg.months,
        custom_terms=partner.rate_pct is not None or partner.months is not None,
        offer_accepted_at=partner.offer_accepted_at,
        details=_details(partner),
        totals=_totals([rw for rw, _ in rewards]),
        clients=sum(1 for r, _ in refs if r.status == "active"),
        paying_clients=len({rw.referral_id for rw, _ in rewards if rw.status != "cancelled"}),
    )
    return (
        out,
        [
            ReferralOut(
                id=r.id,
                client=client_label(u),
                source=r.source,
                created_at=r.created_at,
                reward_until=r.reward_until,
                status=r.status,
                flagged=r.flagged,
                paid_minor=dict(paid.get(r.id, {})),
                reward_minor=dict(earned.get(r.id, {})),
            )
            for r, u in refs
        ],
        [
            RewardOut(
                id=rw.id,
                referral_id=rw.referral_id,
                client=client_label(ref_by_id[rw.referral_id][1])
                if rw.referral_id in ref_by_id
                else "",
                kind=rw.kind,
                purpose=_purpose(purpose, admin),
                currency=rw.currency,
                base_minor=rw.base_minor,
                rate_pct=rw.rate_pct,
                amount_minor=rw.amount_minor,
                status=rw.status,
                available_at=rw.available_at,
                created_at=rw.created_at,
                cancel_reason=rw.cancel_reason,
                can_approve=rw.referral_id in ref_by_id
                and S.can_approve(rw, ref_by_id[rw.referral_id][0], now),
                flagged=rw.referral_id in ref_by_id and ref_by_id[rw.referral_id][0].flagged,
            )
            for rw, purpose in rewards
        ],
        [
            PayoutOut(
                id=p.id,
                currency=p.currency,
                amount_minor=p.amount_minor,
                paid_at=p.paid_at,
                reference=p.reference,
                receipt=p.receipt,
                note=p.note,
            )
            for p in payouts
        ],
    )


def _purpose(purpose: str, admin: bool) -> str:
    """Партнёру — только название услуги, без адреса объекта и названия организации."""
    if admin:
        return purpose
    return purpose.split(". ")[0][:120]


async def _my_partner(db: DbSession, user_id: uuid.UUID) -> Partner | None:
    return (
        await db.execute(select(Partner).where(Partner.user_id == user_id))
    ).scalar_one_or_none()


# ---------- публично ----------


@router.get("/partners/program", response_model=ProgramOut, summary="Условия партнёрской программы")
async def program(db: DbSession) -> ProgramOut:
    return await _program(db)


@router.get("/partners/check/{code}", response_model=CheckOut, summary="Проверить код партнёра")
async def check_code(code: str, db: DbSession) -> CheckOut:
    norm = S.normalize_code(code)
    if norm is None or not (await C.load(db)).enabled:
        return CheckOut(valid=False)
    found = await db.scalar(
        select(Partner.id).where(Partner.code == norm, Partner.status == "active")
    )
    return CheckOut(valid=found is not None)


# ---------- кабинет партнёра ----------


@router.get("/partner/me", response_model=PartnerMeOut, summary="Мой кабинет партнёра")
async def partner_me(current: Auth, db: DbSession) -> PartnerMeOut:
    cfg = await C.load(db)
    partner = await _my_partner(db, current.id)
    referred = bool(
        await db.scalar(select(PartnerReferral.id).where(PartnerReferral.client_id == current.id))
    )
    can_enter = False
    if cfg.enabled and not referred:
        user = await db.get(User, current.id)
        assert user is not None
        fresh = user.created_at >= utcnow() - timedelta(days=cfg.code_days)
        paid = await db.scalar(
            select(PlatformCharge.id)
            .where(PlatformCharge.payer_id == current.id, PlatformCharge.status == "paid")
            .limit(1)
        )
        can_enter = fresh and not paid
    if partner is None:
        return PartnerMeOut(
            program=await _program(db, cfg),
            partner=None,
            referrals=[],
            rewards=[],
            payouts=[],
            referred=referred,
            can_enter_code=can_enter,
        )
    out, refs, rewards, payouts = await _partner_data(db, partner)
    return PartnerMeOut(
        program=await _program(db, cfg),
        partner=out,
        referrals=refs,
        rewards=rewards,
        payouts=payouts,
        referred=referred,
        can_enter_code=can_enter,
    )


@router.post("/partner/join", response_model=PartnerMeOut, summary="Стать партнёром")
async def join(body: JoinIn, current: Auth, request: Request, db: DbSession) -> PartnerMeOut:
    cfg = await C.load(db)
    if not cfg.enabled:
        raise Problem(409, "program-disabled", "Партнёрская программа сейчас закрыта")
    if not body.accept_offer:
        raise Problem(422, "offer-not-accepted", "Примите условия оферты партнёрской программы")
    partner = await _my_partner(db, current.id)
    if partner is None:
        partner = Partner(
            user_id=current.id,
            code=await S.new_code(db),
            kind=body.kind,
            status="active",
            offer_version=C.OFFER_VERSION,
            offer_accepted_at=utcnow(),
            offer_accepted_ip=client_ip(request),
        )
        db.add(partner)
        await db.flush()
        audit(
            db,
            entity_type="partner",
            entity_id=partner.id,
            action="partner.joined",
            actor_id=current.id,
            ip=client_ip(request),
            new={"kind": body.kind, "code": partner.code, "offer_version": C.OFFER_VERSION},
        )
        await db.commit()
    return await partner_me(current, db)


@router.put("/partner/payout-details", response_model=PartnerMeOut, summary="Реквизиты для выплат")
async def save_details(
    body: DetailsIn, current: Auth, request: Request, db: DbSession
) -> PartnerMeOut:
    partner = await _my_partner(db, current.id)
    if partner is None:
        raise Problem(404, "not-partner", "Сначала станьте партнёром")
    if not body.accept_pd:
        raise Problem(
            422,
            "consent-required",
            "Нужно согласие на обработку данных для выплат",
            "Без согласия по 152-ФЗ мы не можем хранить реквизиты и переводить вознаграждение.",
        )
    if body.payee_type == "company" and len(body.payee_inn) != 10:
        raise Problem(422, "inn-invalid", "ИНН организации — 10 цифр")
    if body.payee_type != "company" and len(body.payee_inn) != 12:
        raise Problem(422, "inn-invalid", "ИНН самозанятого или ИП — 12 цифр")
    if not is_valid_inn(body.payee_inn):
        raise Problem(422, "inn-invalid", "Проверьте ИНН: контрольная цифра не сходится")
    if not is_valid_account(body.bank_account, body.bank_bik):
        raise Problem(422, "account-invalid", "Проверьте БИК и номер счёта: они не сходятся")
    partner.payee_type = body.payee_type
    partner.payee_name = body.payee_name.strip()
    partner.payee_inn = body.payee_inn
    partner.bank_name = (body.bank_name or "").strip() or None
    partner.bank_bik = body.bank_bik
    partner.bank_account = body.bank_account
    partner.payout_email = str(body.payout_email) if body.payout_email else None
    partner.payout_consent_version = C.PAYOUT_CONSENT_VERSION
    partner.payout_consent_at = utcnow()
    partner.payout_consent_ip = client_ip(request)
    # Сами реквизиты в журнал не пишем: там только факт изменения и версия согласия.
    audit(
        db,
        entity_type="partner",
        entity_id=partner.id,
        action="partner.payout_details_saved",
        actor_id=current.id,
        ip=client_ip(request),
        new={"payee_type": body.payee_type, "consent_version": C.PAYOUT_CONSENT_VERSION},
    )
    await db.commit()
    return await partner_me(current, db)


@router.delete("/partner/payout-details", response_model=PartnerMeOut, summary="Удалить реквизиты")
async def delete_details(current: Auth, request: Request, db: DbSession) -> PartnerMeOut:
    """Отзыв согласия на обработку данных для выплат: реквизиты стираются."""
    partner = await _my_partner(db, current.id)
    if partner is None:
        raise Problem(404, "not-partner", "Вы не участник партнёрской программы")
    for field in (
        "payee_type",
        "payee_name",
        "payee_inn",
        "bank_name",
        "bank_bik",
        "bank_account",
        "payout_email",
        "payout_consent_version",
        "payout_consent_at",
        "payout_consent_ip",
    ):
        setattr(partner, field, None)
    audit(
        db,
        entity_type="partner",
        entity_id=partner.id,
        action="partner.payout_details_deleted",
        actor_id=current.id,
        ip=client_ip(request),
    )
    await db.commit()
    return await partner_me(current, db)


@router.post("/partner/bind", response_model=PartnerMeOut, summary="Ввести код партнёра")
async def bind_code(body: CodeIn, current: Auth, request: Request, db: DbSession) -> PartnerMeOut:
    user = await db.get(User, current.id)
    assert user is not None
    try:
        await S.bind(db, user, body.code, source="code", ip=client_ip(request), check_window=True)
    except S.BindRefused as e:
        raise Problem(409, f"ref-{e.reason}", S.REFUSALS[e.reason]) from None
    await db.commit()
    return await partner_me(current, db)


# ---------- админка ----------


class AdminPartnerRow(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    name: str
    phone: str
    code: str
    kind: str
    status: str
    rate_pct: Decimal | None
    months: int | None
    admin_note: str | None
    created_at: datetime
    clients: int
    flagged: int
    totals: list[Totals]
    has_details: bool


class AdminPartnerOut(BaseModel):
    row: AdminPartnerRow
    partner: PartnerOut
    referrals: list[ReferralOut]
    rewards: list[RewardOut]
    payouts: list[PayoutOut]


class PartnerPatch(BaseModel):
    status: Literal["active", "blocked"] | None = None
    kind: Kind | None = None
    rate_pct: Decimal | None = Field(default=None, ge=0, le=50, decimal_places=2)
    months: int | None = Field(default=None, ge=1, le=120)
    admin_note: str | None = Field(default=None, max_length=2000)


class ApproveIn(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1, max_length=500)


class CancelIn(BaseModel):
    reason: str = Field(min_length=3, max_length=300)


class ReviewIn(BaseModel):
    decision: Literal["confirm", "reject"]
    reason: str | None = Field(default=None, max_length=300)


class PayoutIn(BaseModel):
    currency: str = Field(default="RUB", min_length=3, max_length=3)
    reference: str | None = Field(default=None, max_length=200)
    receipt: str | None = Field(default=None, max_length=500)
    note: str | None = Field(default=None, max_length=2000)


class AdminBindIn(BaseModel):
    client_phone: str


class FlaggedOut(BaseModel):
    id: uuid.UUID
    partner_id: uuid.UUID
    partner: str
    code: str
    client: str
    created_at: datetime
    flag_reason: str | None


async def _admin_rows(
    db: DbSession, partner_ids: list[uuid.UUID] | None = None
) -> list[AdminPartnerRow]:
    q = (
        select(Partner, User)
        .join(User, User.id == Partner.user_id)
        .order_by(Partner.created_at.desc())
    )
    if partner_ids is not None:
        q = q.where(Partner.id.in_(partner_ids))
    rows = (await db.execute(q)).all()
    ids = [p.id for p, _ in rows]
    clients: dict[uuid.UUID, int] = defaultdict(int)
    flagged: dict[uuid.UUID, int] = defaultdict(int)
    for pid, status, is_flagged in (
        await db.execute(
            select(
                PartnerReferral.partner_id, PartnerReferral.status, PartnerReferral.flagged
            ).where(PartnerReferral.partner_id.in_(ids))
        )
    ).all():
        if status == "active":
            clients[pid] += 1
            if is_flagged:
                flagged[pid] += 1
    rewards: dict[uuid.UUID, list[PartnerReward]] = defaultdict(list)
    for rw in (
        await db.execute(select(PartnerReward).where(PartnerReward.partner_id.in_(ids)))
    ).scalars():
        rewards[rw.partner_id].append(rw)
    return [
        AdminPartnerRow(
            id=p.id,
            user_id=u.id,
            name=u.full_name or "",
            phone=u.phone,
            code=p.code,
            kind=p.kind,
            status=p.status,
            rate_pct=p.rate_pct,
            months=p.months,
            admin_note=p.admin_note,
            created_at=p.created_at,
            clients=clients[p.id],
            flagged=flagged[p.id],
            totals=_totals(rewards[p.id]),
            has_details=bool(p.payout_consent_at and p.bank_account),
        )
        for p, u in rows
    ]


@router.get("/admin/partners/config", response_model=C.PartnerConfig, summary="Настройки программы")
async def get_config(_: PlatformAdmin, db: DbSession) -> C.PartnerConfig:
    return await C.load(db)


@router.put("/admin/partners/config", response_model=C.PartnerConfig, summary="Изменить настройки")
async def put_config(
    body: C.PartnerConfig, current: PlatformAdmin, request: Request, db: DbSession
) -> C.PartnerConfig:
    old = (await C.load(db)).model_dump(mode="json")
    await C.save(db, body)
    audit(
        db,
        entity_type="site_setting",
        entity_id=None,
        action="partners.config_changed",
        actor_id=current.id,
        ip=client_ip(request),
        old=old,
        new=body.model_dump(mode="json"),
    )
    await db.commit()
    return body


@router.get("/admin/partners", response_model=list[AdminPartnerRow], summary="Партнёры")
async def admin_list(_: PlatformAdmin, db: DbSession) -> list[AdminPartnerRow]:
    return await _admin_rows(db)


async def _get_partner(db: DbSession, partner_id: uuid.UUID, lock: bool = False) -> Partner:
    partner = await db.get(Partner, partner_id, with_for_update=lock)
    if partner is None:
        raise Problem(404, "not-found", "Партнёр не найден")
    return partner


@router.get("/admin/partners/{partner_id}", response_model=AdminPartnerOut, summary="Партнёр")
async def admin_get(partner_id: uuid.UUID, _: PlatformAdmin, db: DbSession) -> AdminPartnerOut:
    partner = await _get_partner(db, partner_id)
    out, refs, rewards, payouts = await _partner_data(db, partner, admin=True)
    return AdminPartnerOut(
        row=(await _admin_rows(db, [partner.id]))[0],
        partner=out,
        referrals=refs,
        rewards=rewards,
        payouts=payouts,
    )


@router.patch(
    "/admin/partners/{partner_id}", response_model=AdminPartnerOut, summary="Изменить партнёра"
)
async def admin_patch(
    partner_id: uuid.UUID,
    body: PartnerPatch,
    current: PlatformAdmin,
    request: Request,
    db: DbSession,
) -> AdminPartnerOut:
    partner = await _get_partner(db, partner_id, lock=True)
    old = {}
    new = {}
    for field in body.model_fields_set:
        value = getattr(body, field)
        if field in ("status", "kind") and value is None:
            continue
        old[field] = str(getattr(partner, field))
        setattr(partner, field, value)
        new[field] = str(value)
    audit(
        db,
        entity_type="partner",
        entity_id=partner.id,
        action="partner.changed",
        actor_id=current.id,
        ip=client_ip(request),
        old=old,
        new=new,
    )
    await db.commit()
    return await admin_get(partner_id, current, db)


@router.post(
    "/admin/partners/{partner_id}/referrals",
    response_model=AdminPartnerOut,
    summary="Привязать клиента к партнёру вручную",
)
async def admin_bind(
    partner_id: uuid.UUID,
    body: AdminBindIn,
    current: PlatformAdmin,
    request: Request,
    db: DbSession,
) -> AdminPartnerOut:
    partner = await _get_partner(db, partner_id)
    try:
        phone = normalize_phone(body.client_phone)
    except ValueError:
        raise Problem(422, "phone-invalid", "Проверьте номер телефона клиента") from None
    client = (await db.execute(select(User).where(User.phone == phone))).scalar_one_or_none()
    if client is None:
        raise Problem(404, "client-not-found", "Клиент с таким телефоном ещё не зарегистрирован")
    try:
        await S.bind(
            db,
            client,
            partner.code,
            source="admin",
            ip=client_ip(request),
            actor_id=current.id,
        )
    except S.BindRefused as e:
        raise Problem(409, f"ref-{e.reason}", S.REFUSALS[e.reason]) from None
    await db.commit()
    return await admin_get(partner_id, current, db)


@router.get(
    "/admin/partners-rewards", response_model=list[RewardOut], summary="Начисления на проверку"
)
async def admin_rewards(
    _: PlatformAdmin, db: DbSession, status: str = "pending"
) -> list[RewardOut]:
    now = utcnow()
    rows = (
        await db.execute(
            select(PartnerReward, PartnerReferral, User, PlatformCharge.purpose)
            .join(PartnerReferral, PartnerReferral.id == PartnerReward.referral_id)
            .join(User, User.id == PartnerReferral.client_id)
            .join(PlatformCharge, PlatformCharge.id == PartnerReward.charge_id)
            .where(PartnerReward.status == status)
            .order_by(PartnerReward.created_at.desc())
            .limit(500)
        )
    ).all()
    return [
        RewardOut(
            id=rw.id,
            referral_id=ref.id,
            client=f"{u.full_name or 'Без имени'} · {u.phone}",
            kind=rw.kind,
            purpose=purpose,
            currency=rw.currency,
            base_minor=rw.base_minor,
            rate_pct=rw.rate_pct,
            amount_minor=rw.amount_minor,
            status=rw.status,
            available_at=rw.available_at,
            created_at=rw.created_at,
            cancel_reason=rw.cancel_reason,
            can_approve=S.can_approve(rw, ref, now),
            flagged=ref.flagged,
        )
        for rw, ref, u, purpose in rows
    ]


@router.post("/admin/partners-rewards/approve", summary="Подтвердить начисления к выплате")
async def admin_approve(
    body: ApproveIn, current: PlatformAdmin, request: Request, db: DbSession
) -> dict[str, int]:
    now = utcnow()
    rows = (
        await db.execute(
            select(PartnerReward, PartnerReferral)
            .join(PartnerReferral, PartnerReferral.id == PartnerReward.referral_id)
            .where(PartnerReward.id.in_(body.ids))
            .with_for_update(of=PartnerReward)
        )
    ).all()
    approved = 0
    for rw, ref in rows:
        if not S.can_approve(rw, ref, now):
            continue
        rw.status = "approved"
        rw.approved_at = now
        rw.approved_by = current.id
        approved += 1
        audit(
            db,
            entity_type="partner_reward",
            entity_id=rw.id,
            action="partner.reward_approved",
            actor_id=current.id,
            ip=client_ip(request),
        )
    await db.commit()
    return {"approved": approved, "skipped": len(body.ids) - approved}


@router.post(
    "/admin/partners-rewards/{reward_id}/cancel",
    response_model=RewardOut,
    summary="Отменить начисление",
)
async def admin_cancel(
    reward_id: uuid.UUID,
    body: CancelIn,
    current: PlatformAdmin,
    request: Request,
    db: DbSession,
) -> RewardOut:
    rw = await db.get(PartnerReward, reward_id, with_for_update=True)
    if rw is None:
        raise Problem(404, "not-found", "Начисление не найдено")
    if rw.status not in ("pending", "approved"):
        raise Problem(409, "reward-closed", "Выплаченное или отменённое начисление не изменить")
    rw.status = "cancelled"
    rw.cancel_reason = body.reason
    audit(
        db,
        entity_type="partner_reward",
        entity_id=rw.id,
        action="partner.reward_cancelled",
        actor_id=current.id,
        ip=client_ip(request),
        new={"reason": body.reason},
    )
    await db.commit()
    ref = await db.get(PartnerReferral, rw.referral_id)
    assert ref is not None
    return RewardOut(
        id=rw.id,
        referral_id=rw.referral_id,
        client="",
        kind=rw.kind,
        purpose="",
        currency=rw.currency,
        base_minor=rw.base_minor,
        rate_pct=rw.rate_pct,
        amount_minor=rw.amount_minor,
        status=rw.status,
        available_at=rw.available_at,
        created_at=rw.created_at,
        cancel_reason=rw.cancel_reason,
        flagged=ref.flagged,
    )


@router.get(
    "/admin/partners-flagged", response_model=list[FlaggedOut], summary="Подозрительные привязки"
)
async def admin_flagged(_: PlatformAdmin, db: DbSession) -> list[FlaggedOut]:
    rows = (
        await db.execute(
            select(PartnerReferral, Partner, User)
            .join(Partner, Partner.id == PartnerReferral.partner_id)
            .join(User, User.id == PartnerReferral.client_id)
            .where(PartnerReferral.flagged.is_(True), PartnerReferral.status == "active")
            .order_by(PartnerReferral.created_at.desc())
        )
    ).all()
    return [
        FlaggedOut(
            id=ref.id,
            partner_id=p.id,
            partner=p.code,
            code=p.code,
            client=f"{u.full_name or 'Без имени'} · {u.phone}",
            created_at=ref.created_at,
            flag_reason=ref.flag_reason,
        )
        for ref, p, u in rows
    ]


@router.post(
    "/admin/partners-referrals/{referral_id}/review",
    summary="Решение по подозрительной привязке",
)
async def admin_review(
    referral_id: uuid.UUID,
    body: ReviewIn,
    current: PlatformAdmin,
    request: Request,
    db: DbSession,
) -> dict[str, str]:
    ref = await db.get(PartnerReferral, referral_id, with_for_update=True)
    if ref is None:
        raise Problem(404, "not-found", "Привязка не найдена")
    ref.reviewed_by = current.id
    ref.reviewed_at = utcnow()
    if body.decision == "confirm":
        ref.flagged = False
    else:
        ref.status = "rejected"
        ref.flagged = False
        reason = body.reason or "Привязка отклонена администратором"
        for rw in (
            await db.execute(
                select(PartnerReward).where(
                    PartnerReward.referral_id == ref.id,
                    PartnerReward.status.in_(("pending", "approved")),
                    PartnerReward.kind == "accrual",
                )
            )
        ).scalars():
            rw.status = "cancelled"
            rw.cancel_reason = reason
    audit(
        db,
        entity_type="partner_referral",
        entity_id=ref.id,
        action=f"partner.referral_{body.decision}ed",
        actor_id=current.id,
        ip=client_ip(request),
        new={"reason": body.reason},
    )
    await db.commit()
    return {"status": ref.status}


@router.post(
    "/admin/partners/{partner_id}/payouts",
    response_model=AdminPartnerOut,
    status_code=201,
    summary="Отметить выплату партнёру",
)
async def admin_payout(
    partner_id: uuid.UUID,
    body: PayoutIn,
    current: PlatformAdmin,
    request: Request,
    db: DbSession,
) -> AdminPartnerOut:
    partner = await _get_partner(db, partner_id, lock=True)
    if not (partner.payout_consent_at and partner.bank_account and partner.payee_inn):
        raise Problem(
            409,
            "no-payout-details",
            "У партнёра нет реквизитов для выплаты",
            "Партнёр заполняет их в своём кабинете вместе с согласием на обработку данных.",
        )
    currency = body.currency.upper()
    rewards = list(
        (
            await db.execute(
                select(PartnerReward)
                .where(
                    PartnerReward.partner_id == partner.id,
                    PartnerReward.status == "approved",
                    PartnerReward.currency == currency,
                    PartnerReward.payout_id.is_(None),
                )
                .with_for_update()
            )
        ).scalars()
    )
    total = sum(r.amount_minor for r in rewards)
    if total <= 0:
        raise Problem(409, "nothing-to-pay", "Нет подтверждённых начислений к выплате")
    now = utcnow()
    payout = PartnerPayout(
        partner_id=partner.id,
        currency=currency,
        amount_minor=total,
        paid_at=now,
        paid_by=current.id,
        reference=body.reference,
        receipt=body.receipt,
        note=body.note,
        payee_snapshot={
            "payee_type": partner.payee_type,
            "payee_name": partner.payee_name,
            "payee_inn": partner.payee_inn,
            "bank_name": partner.bank_name,
            "bank_bik": partner.bank_bik,
            "bank_account": partner.bank_account,
        },
    )
    db.add(payout)
    await db.flush()
    for r in rewards:
        r.status = "paid"
        r.payout_id = payout.id
    audit(
        db,
        entity_type="partner_payout",
        entity_id=payout.id,
        action="partner.payout_marked",
        actor_id=current.id,
        ip=client_ip(request),
        new={"amount_minor": total, "currency": currency, "rewards": len(rewards)},
    )
    await db.commit()
    return await admin_get(partner_id, current, db)
