"""Модель «Надзор + CRM» (вторая модель работы рядом с «Под ключ»).

* Заказчик выбирает модель при создании объекта (``work_model = nadzor``) и тариф надзора.
  Платит платформе за надзор — разово или помесячно — обычным эквайрингом.
* За работы заказчик и подрядчик рассчитываются напрямую, без платформы. Резерв этапа в
  безопасной сделке в этой модели закрыт. Платформа даёт сигнал: этап принят экспертом и
  заказчиком — можно платить; не принят — не платите.
* Подрядчик подключает подписку CRM (Бригада / Компания / Про) и платит помесячно.

Тарифы и страны — ``tariffs.py``; администратор меняет их в админке.
"""

import uuid
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select

from app.core.access import load_object
from app.core.audit import audit
from app.core.deps import Auth, DbSession, PlatformAdmin, client_ip
from app.core.problems import Problem
from app.core.security import utcnow
from app.domain import modules as M
from app.domain.statuses import ensure_transition
from app.models import (
    CrmSubscription,
    Organization,
    Payment,
    PlatformCharge,
    RepairObject,
    ServiceOrder,
    SiteSetting,
    Stage,
    User,
)
from app.models.enums import (
    ObjectStatus,
    OrgRole,
    OrgType,
    ServiceOrderStatus,
    StageStatus,
)
from app.modules.nadzor import tariffs as T
from app.modules.notifications import service as notes
from app.modules.objects.modules import sync_work_model
from app.modules.partners import service as partners
from app.modules.payments import terminal as pay_terminal
from app.modules.payments.bank import BankEvent, ChargeItem, get_bank

router = APIRouter(tags=["nadzor"])

WorkModel = Literal["turnkey", "nadzor"]
# Пока ремонт не начался, модель можно сменить.
SWITCHABLE = {ObjectStatus.draft, ObjectStatus.survey, ObjectStatus.estimating}
CHARGE_TTL = timedelta(hours=24)
CRM_MONTH = timedelta(days=30)

# Названия для чеков и СМС. Интерфейс берёт переводы из web/lib/i18n.ts.
TARIFF_RU = {
    "start": "Старт",
    "standard": "Стандарт",
    "lux": "Люкс",
    "control": "Контроль",
    "project": "Проект + Контроль",
    "builder": "Свой объект",
}
PACK_RU = {
    "one": "Приёмка этапа",
    "final": "Финальная приёмка",
    "pack3": "Пакет «3 приёмки»",
    "all": "Пакет «Каждый этап»",
}
PLAN_RU = {"crew": "Бригада", "company": "Компания", "pro": "Про"}
CURRENCY_SIGN = {"RUB": "₽", "KZT": "₸", "UZS": "сум", "AED": "AED", "USD": "$", "EUR": "€"}


def money_text(minor: int, currency: str) -> str:
    exp = T.CURRENCY_EXPONENT.get(currency, 2)
    major = Decimal(minor) / (10**exp)
    whole = f"{int(major):,}".replace(",", " ")
    frac = major - int(major)
    text = whole if not frac else f"{whole},{str(frac)[2:4].ljust(2, '0')}"
    return f"{text} {CURRENCY_SIGN.get(currency, currency)}"


# ---------- схемы ----------


class TariffOut(BaseModel):
    code: str
    price_m2: Decimal
    min_price: Decimal
    visits: int
    cameras: int
    base_price: Decimal
    included_m2: Decimal
    monthly_price: Decimal | None
    enabled: bool


class CountryOut(BaseModel):
    code: str
    active: bool
    currency: str
    locale: str
    vat_pct: Decimal
    crm_vat_pct: Decimal
    duration_months: int
    monthly_markup_pct: Decimal
    tariffs: list[TariffOut]
    crm: dict[str, Decimal]
    crm_trial_days: int
    inspector: T.InspectorIn | None
    module_discounts: dict[str, Decimal] = Field(default_factory=dict)


class TariffsOut(BaseModel):
    countries: list[CountryOut]
    default_country: str
    supervision_offer_version: str = T.SUPERVISION_OFFER_VERSION
    crm_offer_version: str = T.CRM_OFFER_VERSION


class QuoteOut(BaseModel):
    country: str
    currency: str
    tariff: str
    billing: str
    area_m2: Decimal
    price_m2_minor: int
    months: int
    once_minor: int
    total_minor: int
    installment_minor: int
    visits: int
    cameras: int
    vat_pct: Decimal
    discount_pct: Decimal = Decimal(0)
    full_once_minor: int = 0


class ChargeOut(BaseModel):
    id: uuid.UUID
    kind: str
    status: str
    amount_minor: int
    currency: str
    purpose: str
    period: int
    visits: int | None = None
    pay_url: str | None
    expires_at: datetime | None
    paid_at: datetime | None
    created_at: datetime
    object_id: uuid.UUID | None
    org_id: uuid.UUID | None
    # Кто выставил счёт: fake — имитация (тестовая страница оплаты), tbank — Т-Банк.
    gateway: str = "fake"
    # Счёт через тестовый терминал Т-Банка: деньги не списываются.
    test_mode: bool = False


class StageSignal(BaseModel):
    stage_id: uuid.UUID
    seq: int
    title: str
    status: StageStatus
    # pay — этап принят, можно платить подрядчику; paid — заказчик отметил оплату;
    # wait — этап не принят, не платите; idle — этап ещё не начат.
    signal: Literal["pay", "paid", "wait", "idle"]


class SupervisionOut(BaseModel):
    id: uuid.UUID
    object_id: uuid.UUID
    country: str
    currency: str
    tariff: str
    billing: str
    area_m2: Decimal
    price_m2_minor: int
    months: int
    total_minor: int
    installment_minor: int
    paid_minor: int
    visits_included: int
    visits_used: int
    cameras: int
    status: str
    offer_version: str
    offer_accepted_at: datetime
    next_payment_minor: int | None
    charges: list[ChargeOut]
    # builder_first — «Свой объект» бесплатно по акции для строителей.
    promo: str | None = None


class ObjectSupervisionOut(BaseModel):
    work_model: str
    plan: SupervisionOut | None
    signals: list[StageSignal]


class WorkModelIn(BaseModel):
    work_model: WorkModel


class SupervisionIn(BaseModel):
    tariff: T.Tariff
    billing: T.Billing = "once"
    country: str | None = Field(default=None, min_length=2, max_length=2)
    area_m2: Decimal | None = Field(default=None, gt=0, le=2000, decimal_places=2)
    accept_offer: bool


class VisitsIn(BaseModel):
    pack: T.InspectorPack


class CrmIn(BaseModel):
    plan: T.CrmPlan
    country: str | None = Field(default=None, min_length=2, max_length=2)
    accept_offer: bool


class CrmOut(BaseModel):
    org_id: uuid.UUID
    plan: str
    country: str
    currency: str
    price_minor: int
    status: str
    paid_until: datetime | None
    offer_version: str
    charges: list[ChargeOut]


class CrmStateOut(BaseModel):
    subscription: CrmOut | None
    nadzor_objects: int


class FakePayIn(BaseModel):
    success: bool = True


# ---------- тарифы ----------


def _country_out(code: str, c: T.CountryIn) -> CountryOut:
    return CountryOut(
        code=code,
        active=c.active,
        currency=c.currency,
        locale=c.locale,
        vat_pct=c.vat_pct,
        crm_vat_pct=c.crm_vat_pct,
        duration_months=c.duration_months,
        monthly_markup_pct=c.monthly_markup_pct,
        tariffs=[
            TariffOut(code=k, **c.tariffs[k].model_dump())  # type: ignore[index]
            for k in T.TARIFFS
            if k in c.tariffs
        ],
        crm=c.crm.model_dump(),
        crm_trial_days=c.crm_trial_days,
        inspector=c.inspector,
        module_discounts=c.module_discounts,
    )


def _active_country(cfg: T.NadzorConfig, code: str | None) -> str:
    code = (code or T.DEFAULT_COUNTRY).upper()
    c = cfg.countries.get(code)
    if c is None or not c.active:
        raise Problem(
            409,
            "country-not-available",
            "В этой стране надзор пока не запущен",
            "Сейчас доступны: " + ", ".join(k for k, v in cfg.countries.items() if v.active),
        )
    return code


@router.get("/nadzor/tariffs", response_model=TariffsOut, summary="Тарифы надзора и CRM")
async def get_tariffs(db: DbSession) -> TariffsOut:
    cfg = await T.load_config(db)
    active = [k for k, v in cfg.countries.items() if v.active]
    return TariffsOut(
        countries=[_country_out(k, v) for k, v in cfg.countries.items()],
        default_country=T.DEFAULT_COUNTRY if T.DEFAULT_COUNTRY in active else active[0],
    )


@router.get("/nadzor/quote", response_model=QuoteOut, summary="Расчёт цены надзора")
async def get_quote(
    db: DbSession,
    tariff: T.Tariff,
    area_m2: Decimal = Query(gt=0, le=2000),
    billing: T.Billing = "once",
    country: str | None = None,
    off: str | None = Query(
        default=None, max_length=100, description="Выключенные модули через запятую"
    ),
) -> QuoteOut:
    cfg = await T.load_config(db)
    off_list = [m for m in (off or "").split(",") if m in M.MODULES]
    q = T.quote(cfg, _active_country(cfg, country), tariff, billing, area_m2, off_list)
    return QuoteOut(**q.__dict__)


@router.get("/admin/nadzor/config", response_model=T.NadzorConfig, summary="Тарифы надзора (админ)")
async def admin_config(current: PlatformAdmin, db: DbSession) -> T.NadzorConfig:
    return await T.load_config(db)


@router.put(
    "/admin/nadzor/config", response_model=T.NadzorConfig, summary="Изменить тарифы надзора"
)
async def admin_set_config(
    body: T.NadzorConfig, current: PlatformAdmin, request: Request, db: DbSession
) -> T.NadzorConfig:
    old = (await T.load_config(db)).model_dump(mode="json")
    new = body.model_dump(mode="json")
    row = await db.get(SiteSetting, T.SETTING_KEY)
    if row is None:
        db.add(SiteSetting(key=T.SETTING_KEY, value=new))
    else:
        row.value = new
    audit(
        db,
        entity_type="site_setting",
        entity_id=None,
        action="nadzor_tariffs_changed",
        actor_id=current.user.id,
        ip=client_ip(request),
        old=old,
        new=new,
    )
    await db.commit()
    return body


class AdminPlanRow(BaseModel):
    object_id: uuid.UUID
    address: str
    tariff: str
    billing: str
    country: str
    currency: str
    total_minor: int
    paid_minor: int
    status: str
    created_at: datetime


class AdminSubRow(BaseModel):
    org_id: uuid.UUID
    org_name: str
    plan: str
    currency: str
    price_minor: int
    status: str
    paid_until: datetime | None


class AdminOverviewOut(BaseModel):
    plans: list[AdminPlanRow]
    subscriptions: list[AdminSubRow]
    # Получено платформой, по валютам (минимальные единицы).
    revenue: dict[str, int]


@router.get(
    "/admin/nadzor/overview", response_model=AdminOverviewOut, summary="Надзор и CRM: сводка"
)
async def admin_overview(current: PlatformAdmin, db: DbSession) -> AdminOverviewOut:
    from app.models import SupervisionPlan

    plans = (
        await db.execute(
            select(SupervisionPlan, RepairObject.address_text)
            .join(RepairObject, RepairObject.id == SupervisionPlan.object_id)
            .order_by(SupervisionPlan.created_at.desc())
            .limit(200)
        )
    ).all()
    subs = (
        await db.execute(
            select(CrmSubscription, Organization.legal_name)
            .join(Organization, Organization.id == CrmSubscription.org_id)
            .order_by(CrmSubscription.created_at.desc())
            .limit(200)
        )
    ).all()
    revenue = {
        cur: int(total)
        for cur, total in (
            await db.execute(
                select(PlatformCharge.currency, func.sum(PlatformCharge.amount_minor))
                .where(PlatformCharge.status == "paid", PlatformCharge.kind != "test")
                .group_by(PlatformCharge.currency)
            )
        ).all()
    }
    return AdminOverviewOut(
        plans=[
            AdminPlanRow(
                object_id=p.object_id,
                address=addr,
                tariff=p.tariff,
                billing=p.billing,
                country=p.country,
                currency=p.currency,
                total_minor=p.total_minor,
                paid_minor=p.paid_minor,
                status=p.status,
                created_at=p.created_at,
            )
            for p, addr in plans
        ],
        subscriptions=[
            AdminSubRow(
                org_id=s.org_id,
                org_name=name,
                plan=s.plan,
                currency=s.currency,
                price_minor=s.price_minor,
                status=_crm_status(s),
                paid_until=s.paid_until,
            )
            for s, name in subs
        ],
        revenue=revenue,
    )


# ---------- модель объекта и тариф надзора ----------


def charge_out(c: PlatformCharge) -> ChargeOut:
    return ChargeOut(
        id=c.id,
        kind=c.kind,
        status=c.status,
        amount_minor=c.amount_minor,
        currency=c.currency,
        purpose=c.purpose,
        period=c.period,
        visits=c.visits,
        pay_url=c.pay_url if c.status == "pending" else None,
        expires_at=c.expires_at,
        paid_at=c.paid_at,
        created_at=c.created_at,
        object_id=c.object_id,
        org_id=c.org_id,
        gateway=str((c.bank_payload or {}).get("gateway") or get_bank().name),
        test_mode=(c.bank_payload or {}).get("mode") == "test",
    )


async def _plan(db: DbSession, object_id: uuid.UUID, lock: bool = False):  # type: ignore[no-untyped-def]
    from app.models import SupervisionPlan

    stmt = select(SupervisionPlan).where(SupervisionPlan.object_id == object_id)
    if lock:
        stmt = stmt.with_for_update()
    return (await db.execute(stmt)).scalar_one_or_none()


async def visits_used(db: DbSession, object_id: uuid.UUID) -> int:
    """Выезды эксперта по надзору: заказанные бесплатно (в счёт тарифа) и не отменённые."""
    return int(
        await db.scalar(
            select(func.count())
            .select_from(ServiceOrder)
            .where(
                ServiceOrder.object_id == object_id,
                ServiceOrder.price_kop == 0,
                ServiceOrder.status != ServiceOrderStatus.cancelled,
            )
        )
        or 0
    )


async def included_visit_left(db: DbSession, obj: RepairObject) -> bool:
    """Есть ли у объекта оплаченный надзор с неизрасходованными выездами эксперта."""
    if obj.work_model != "nadzor":
        return False
    plan = await _plan(db, obj.id)
    if plan is None or plan.status not in ("active", "paid"):
        return False
    return await visits_used(db, obj.id) < plan.visits_included


async def stop_points_apply(db: DbSession, obj: RepairObject) -> bool:
    """Ждут ли стоп-точки проверку инспектора платформы. В тарифах сервиса без выездов
    («Контроль», «Проект + Контроль», «Свой объект») этап принимает заказчик сам, а приёмщика
    заказывает по желанию."""
    if obj.work_model != "nadzor":
        return True
    if not M.is_on(obj.modules, "inspector"):
        # Выезды специалиста выключены: этап принимает заказчик сам.
        return False
    plan = await _plan(db, obj.id)
    return plan is None or plan.tariff not in T.SELF_ACCEPT_TARIFFS


def stage_signal(st: StageStatus) -> str:
    if st == StageStatus.accepted:
        return "pay"
    if st == StageStatus.paid:
        return "paid"
    if st == StageStatus.planned:
        return "idle"
    return "wait"


async def _state(db: DbSession, obj: RepairObject) -> ObjectSupervisionOut:
    plan = await _plan(db, obj.id)
    plan_out = None
    if plan is not None:
        charges = (
            await db.execute(
                select(PlatformCharge)
                .where(PlatformCharge.supervision_id == plan.id)
                .order_by(PlatformCharge.created_at.desc())
            )
        ).scalars()
        left = plan.total_minor - plan.paid_minor
        plan_out = SupervisionOut(
            id=plan.id,
            object_id=plan.object_id,
            country=plan.country,
            currency=plan.currency,
            tariff=plan.tariff,
            billing=plan.billing,
            area_m2=plan.area_m2,
            price_m2_minor=plan.price_m2_minor,
            months=plan.months,
            total_minor=plan.total_minor,
            installment_minor=plan.installment_minor,
            paid_minor=plan.paid_minor,
            visits_included=plan.visits_included,
            visits_used=await visits_used(db, obj.id),
            cameras=plan.cameras,
            status=plan.status,
            offer_version=plan.offer_version,
            offer_accepted_at=plan.offer_accepted_at,
            next_payment_minor=min(left, plan.installment_minor) if left > 0 else None,
            charges=[charge_out(c) for c in charges],
            promo=plan.promo,
        )
    stages = (
        await db.execute(
            select(Stage)
            .where(Stage.object_id == obj.id, Stage.deleted_at.is_(None))
            .order_by(Stage.seq)
        )
    ).scalars()
    signals = (
        [
            StageSignal(
                stage_id=s.id,
                seq=s.seq,
                title=s.title,
                status=s.status,
                signal=stage_signal(s.status),  # type: ignore[arg-type]
            )
            for s in stages
        ]
        if obj.work_model == "nadzor" and M.is_on(obj.modules, "nadzor")
        else []
    )
    return ObjectSupervisionOut(work_model=obj.work_model, plan=plan_out, signals=signals)


@router.get(
    "/objects/{object_id}/supervision",
    response_model=ObjectSupervisionOut,
    summary="Надзор по объекту",
)
async def get_supervision(
    object_id: uuid.UUID, current: Auth, db: DbSession
) -> ObjectSupervisionOut:
    access = await load_object(db, current, object_id)
    return await _state(db, access.obj)


@router.put(
    "/objects/{object_id}/work-model",
    response_model=ObjectSupervisionOut,
    summary="Сменить модель работы",
)
async def set_work_model(
    object_id: uuid.UUID, body: WorkModelIn, current: Auth, request: Request, db: DbSession
) -> ObjectSupervisionOut:
    access = await load_object(db, current, object_id, lock=True)
    if not (access.is_customer or access.is_admin):
        raise Problem(403, "forbidden", "Модель работы выбирает заказчик")
    obj = access.obj
    if obj.work_model == body.work_model:
        return await _state(db, obj)
    if obj.status not in SWITCHABLE:
        raise Problem(
            409,
            "work-model-locked",
            "Модель уже не сменить",
            "Модель работы меняется только до утверждения сметы.",
        )
    if await db.scalar(select(Payment.id).where(Payment.object_id == obj.id).limit(1)):
        raise Problem(409, "work-model-locked", "По объекту уже были платежи через банк")
    plan = await _plan(db, obj.id, lock=True)
    if plan is not None:
        if plan.paid_minor > 0:
            raise Problem(
                409,
                "work-model-locked",
                "Надзор уже оплачен",
                "Чтобы перейти на «Под ключ», напишите в поддержку: вернём оплату за надзор.",
            )
        await db.execute(delete(PlatformCharge).where(PlatformCharge.supervision_id == plan.id))
        await db.delete(plan)
    old = obj.work_model
    obj.work_model = body.work_model
    sync_work_model(obj)
    audit(
        db,
        entity_type="object",
        entity_id=obj.id,
        action="object.work_model_changed",
        actor_id=current.id,
        ip=client_ip(request),
        old={"work_model": old},
        new={"work_model": body.work_model},
    )
    await db.commit()
    return await _state(db, obj)


@router.post(
    "/objects/{object_id}/supervision",
    response_model=ObjectSupervisionOut,
    summary="Выбрать тариф надзора",
)
async def choose_supervision(
    object_id: uuid.UUID, body: SupervisionIn, current: Auth, request: Request, db: DbSession
) -> ObjectSupervisionOut:
    from app.models import SupervisionPlan

    access = await load_object(db, current, object_id, lock=True)
    builder = body.tariff in T.BUILDER_TARIFFS
    if builder:
        if OrgRole.contractor_admin not in access.contractor_roles:
            raise Problem(403, "forbidden", "«Свой объект» подключает руководитель подрядчика")
        if body.billing != "once":
            raise Problem(422, "billing-once", "«Свой объект» оплачивается один раз")
    elif not access.is_customer:
        raise Problem(403, "forbidden", "Тариф надзора выбирает заказчик")
    obj = access.obj
    if obj.work_model != "nadzor":
        raise Problem(409, "not-nadzor", "Объект ведётся по модели «Под ключ»")
    if obj.status in (ObjectStatus.cancelled, ObjectStatus.completed):
        raise Problem(409, "object-closed", "Объект закрыт")
    if not body.accept_offer:
        raise Problem(422, "offer-not-accepted", "Примите условия оферты на надзор")
    cfg = await T.load_config(db)
    country = _active_country(cfg, body.country)
    tariff_cfg = cfg.countries[country].tariffs.get(body.tariff)  # type: ignore[call-overload]
    if tariff_cfg is None or not tariff_cfg.enabled:
        raise Problem(409, "tariff-not-available", "Этот тариф сейчас недоступен")
    area = body.area_m2 or obj.area_m2
    if not area:
        raise Problem(422, "area-required", "Укажите площадь квартиры: цена надзора за м²")
    plan = await _plan(db, obj.id, lock=True)
    if plan is not None and plan.paid_minor > 0:
        raise Problem(
            409,
            "plan-paid",
            "Надзор уже оплачен",
            "Сменить тариф после оплаты можно через поддержку.",
        )
    if body.area_m2 and body.area_m2 != obj.area_m2:
        obj.area_m2 = body.area_m2
    q = T.quote(cfg, country, body.tariff, body.billing, Decimal(area), M.off_modules(obj.modules))
    if plan is None:
        plan = SupervisionPlan(object_id=obj.id, created_by=current.id)
        db.add(plan)
    else:
        await db.execute(delete(PlatformCharge).where(PlatformCharge.supervision_id == plan.id))
    plan.country = q.country
    plan.currency = q.currency
    plan.tariff = q.tariff
    plan.billing = q.billing
    plan.area_m2 = q.area_m2
    plan.price_m2_minor = q.price_m2_minor
    plan.months = q.months
    plan.total_minor = q.total_minor
    plan.installment_minor = q.installment_minor
    plan.paid_minor = 0
    plan.visits_included = q.visits
    plan.cameras = q.cameras
    plan.status = "new"
    plan.offer_version = T.SUPERVISION_OFFER_VERSION
    plan.offer_accepted_at = utcnow()
    plan.offer_accepted_ip = client_ip(request)
    plan.promo = None
    if builder and await partners.builder_promo_available(db, obj.contractor_org_id, obj.id):
        # Акция: первый «Свой объект» строителя бесплатно. Счёт не нужен, тариф сразу действует.
        plan.promo = partners.BUILDER_PROMO
        plan.total_minor = 0
        plan.installment_minor = 0
        plan.status = "paid"
    await db.flush()
    audit(
        db,
        entity_type="supervision_plan",
        entity_id=plan.id,
        action="supervision.chosen",
        actor_id=current.id,
        ip=client_ip(request),
        new={
            "tariff": q.tariff,
            "billing": q.billing,
            "country": q.country,
            "total_minor": q.total_minor,
            "discount_pct": str(q.discount_pct),
            "offer_version": T.SUPERVISION_OFFER_VERSION,
            "promo": plan.promo,
        },
    )
    await db.commit()
    return await _state(db, obj)


async def _open_charge(
    db: DbSession,
    *,
    kind: str,
    amount_minor: int,
    currency: str,
    purpose: str,
    item_name: str,
    vat_pct: float,
    period: int,
    payer: User,
    visits: int | None = None,
    **link: uuid.UUID,
) -> PlatformCharge:
    """Счёт на оплату услуги платформы. Повторное нажатие отдаёт тот же живой счёт."""
    column, value = next(
        (k, v) for k, v in link.items() if k in ("supervision_id", "subscription_id")
    )
    existing = (
        await db.execute(
            select(PlatformCharge)
            .where(
                getattr(PlatformCharge, column) == value,
                PlatformCharge.kind == kind,
                PlatformCharge.status == "pending",
                PlatformCharge.period == period,
            )
            .order_by(PlatformCharge.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()
    if (
        existing is not None
        and existing.amount_minor == amount_minor
        and existing.expires_at is not None
        and existing.expires_at > utcnow()
    ):
        return existing
    if existing is not None:
        existing.status = "failed"
    charge = PlatformCharge(
        kind=kind,
        payer_id=payer.id,
        amount_minor=amount_minor,
        currency=currency,
        purpose=purpose[:300],
        period=period,
        visits=visits,
        status="pending",
        **link,
    )
    db.add(charge)
    await db.flush()
    bank = await pay_terminal.charge_bank(db)
    result = await bank.create_charge(
        charge.id,
        amount_minor,
        purpose,
        ChargeItem(item_name, amount_minor, vat_pct, payer.phone),
    )
    charge.bank_payload = {**(charge.bank_payload or {}), **pay_terminal.charge_meta(bank)}
    charge.bank_op_id = result.bank_op_id
    charge.pay_url = result.pay_url
    charge.expires_at = min(result.expires_at, utcnow() + CHARGE_TTL)
    return charge


@router.post(
    "/objects/{object_id}/supervision/pay",
    response_model=ChargeOut,
    status_code=201,
    summary="Оплатить надзор",
)
async def pay_supervision(
    object_id: uuid.UUID, current: Auth, request: Request, db: DbSession
) -> ChargeOut:
    access = await load_object(db, current, object_id, lock=True)
    plan = await _plan(db, object_id, lock=True)
    if plan is not None and plan.tariff in T.BUILDER_TARIFFS:
        if OrgRole.contractor_admin not in access.contractor_roles:
            raise Problem(403, "forbidden", "«Свой объект» оплачивает руководитель подрядчика")
    elif not access.is_customer:
        raise Problem(403, "forbidden", "Надзор оплачивает заказчик")
    if plan is None:
        raise Problem(409, "no-plan", "Сначала выберите тариф надзора")
    left = plan.total_minor - plan.paid_minor
    if left <= 0:
        raise Problem(409, "plan-paid", "Надзор оплачен полностью")
    if plan.currency != "RUB" and (await pay_terminal.charge_bank(db)).name == "tbank":
        raise Problem(
            409,
            "currency-not-supported",
            "Оплата в этой валюте пока не подключена",
            "Банк для этой страны подключим при запуске.",
        )
    amount = min(left, plan.installment_minor)
    period = plan.paid_minor // plan.installment_minor + 1
    cfg = await T.load_config(db)
    vat = float(cfg.countries[plan.country].vat_pct) if plan.country in cfg.countries else 0.0
    name = (
        f"Сервис ремонта, тариф «{TARIFF_RU[plan.tariff]}»"
        if plan.tariff in T.SELF_ACCEPT_TARIFFS
        else f"Надзор за ремонтом, тариф «{TARIFF_RU[plan.tariff]}»"
    )
    if plan.billing == "monthly":
        name += f", платёж {period} из {plan.months}"
    charge = await _open_charge(
        db,
        kind="supervision",
        amount_minor=amount,
        currency=plan.currency,
        purpose=f"{name}. {access.obj.address_text}",
        item_name=name,
        vat_pct=vat,
        period=period,
        payer=current.user,
        supervision_id=plan.id,
        object_id=access.obj.id,
    )
    audit(
        db,
        entity_type="platform_charge",
        entity_id=charge.id,
        action="charge.created",
        actor_id=current.id,
        ip=client_ip(request),
        new={"kind": "supervision", "amount_minor": amount, "currency": plan.currency},
    )
    await db.commit()
    return charge_out(charge)


@router.post(
    "/objects/{object_id}/supervision/visits",
    response_model=ChargeOut,
    status_code=201,
    summary="Оплатить выезды приёмщика",
)
async def pay_visits(
    object_id: uuid.UUID, body: VisitsIn, current: Auth, request: Request, db: DbSession
) -> ChargeOut:
    """Наш приёмщик по желанию заказчика: разовая приёмка или пакет. После оплаты выезды
    добавляются к объекту, и заказ «Умной приёмки» идёт в счёт оплаченных выездов."""
    access = await load_object(db, current, object_id, lock=True)
    if not access.is_customer:
        raise Problem(403, "forbidden", "Приёмщика заказывает заказчик")
    M.require(access.obj, "inspector")
    plan = await _plan(db, object_id, lock=True)
    if plan is None or plan.status not in ("active", "paid"):
        raise Problem(409, "supervision-not-paid", "Сначала оплатите тариф")
    if plan.currency != "RUB" and (await pay_terminal.charge_bank(db)).name == "tbank":
        raise Problem(409, "currency-not-supported", "Оплата в этой валюте пока не подключена")
    cfg = await T.load_config(db)
    country = cfg.countries.get(plan.country)
    if country is None or country.inspector is None:
        raise Problem(409, "inspector-not-available", "Приёмщик в этой стране пока недоступен")
    n = T.pack_visits(country.inspector, body.pack)
    amount = T.to_minor(getattr(country.inspector, body.pack), plan.currency)
    name = f"{PACK_RU[body.pack]}: выездов приёмщика {n}"
    charge = await _open_charge(
        db,
        kind="visits",
        amount_minor=amount,
        currency=plan.currency,
        purpose=f"{name}. {access.obj.address_text}",
        item_name=name,
        vat_pct=float(country.vat_pct),
        period=1,
        payer=current.user,
        visits=n,
        supervision_id=plan.id,
        object_id=access.obj.id,
    )
    audit(
        db,
        entity_type="platform_charge",
        entity_id=charge.id,
        action="charge.created",
        actor_id=current.id,
        ip=client_ip(request),
        new={"kind": "visits", "pack": body.pack, "amount_minor": amount, "visits": n},
    )
    await db.commit()
    return charge_out(charge)


# ---------- этапы в модели надзора ----------


async def _stage(db: DbSession, current, stage_id: uuid.UUID):  # type: ignore[no-untyped-def]
    stage = await db.get(Stage, stage_id, with_for_update=True)
    if stage is None or stage.deleted_at is not None:
        raise Problem(404, "not-found", "Этап не найден")
    access = await load_object(db, current, stage.object_id, lock=True)
    if access.obj.work_model != "nadzor":
        raise Problem(
            409, "not-nadzor", "Объект ведётся по модели «Под ключ»: этап открывает резерв"
        )
    return stage, access


@router.post(
    "/stages/{stage_id}/open",
    summary="Открыть этап (модель надзора: без резерва)",
)
async def open_stage(
    stage_id: uuid.UUID, current: Auth, request: Request, db: DbSession
) -> dict[str, str]:
    """В модели надзора деньги на этап не резервируются: стороны договорились об оплате сами.
    Этап открывает заказчик или подрядчик, после этого прораб начинает работы."""
    stage, access = await _stage(db, current, stage_id)
    if not (access.is_customer or access.is_crew or access.is_admin):
        raise Problem(403, "forbidden", "Этап открывает заказчик или подрядчик")
    obj = access.obj
    if obj.contractor_org_id is None:
        raise Problem(409, "no-contractor", "Сначала выберите подрядчика")
    if obj.status not in (ObjectStatus.contracting, ObjectStatus.active):
        raise Problem(409, "object-not-contracted", "Сначала утвердите полную смету")
    plan = await _plan(db, obj.id)
    if plan is None or plan.status not in ("active", "paid"):
        raise Problem(
            409,
            "supervision-not-paid",
            "Надзор не оплачен",
            "Этапы открываются после оплаты тарифа.",
        )
    if stage.status != StageStatus.planned:
        raise Problem(409, "stage-open", "Этап уже открыт")
    # Тот же путь статусов, что и у резерва: «запланирован» → «оплата» → «готов к работе»,
    # только без денег в банке.
    for target in (StageStatus.funding, StageStatus.ready):
        ensure_transition("stage", stage.status, target)
        stage.status = target
    if obj.status == ObjectStatus.contracting:
        ensure_transition("object", obj.status, ObjectStatus.active)
        obj.status = ObjectStatus.active
    audit(
        db,
        entity_type="stage",
        entity_id=stage.id,
        action="stage.opened_direct",
        actor_id=current.id,
        ip=client_ip(request),
        old={"status": StageStatus.planned},
        new={"status": StageStatus.ready},
    )
    await db.commit()
    return {"status": stage.status.value}


@router.post(
    "/stages/{stage_id}/paid-direct",
    summary="Заказчик отметил, что оплатил этап подрядчику напрямую",
)
async def mark_paid_direct(
    stage_id: uuid.UUID, current: Auth, request: Request, db: DbSession
) -> dict[str, str]:
    stage, access = await _stage(db, current, stage_id)
    if not access.is_customer:
        raise Problem(403, "forbidden", "Оплату отмечает заказчик")
    if stage.status != StageStatus.accepted:
        raise Problem(
            409,
            "stage-not-accepted",
            "Этап ещё не принят",
            "Не платите подрядчику, пока эксперт и вы не примете этап.",
        )
    ensure_transition("stage", stage.status, StageStatus.paid)
    stage.status = StageStatus.paid
    audit(
        db,
        entity_type="stage",
        entity_id=stage.id,
        action="stage.paid_direct",
        actor_id=current.id,
        ip=client_ip(request),
        new={"status": StageStatus.paid},
    )
    await db.commit()
    return {"status": stage.status.value}


# ---------- подписка CRM ----------


def _crm_status(s: CrmSubscription) -> str:
    now = utcnow()
    if s.paid_until and s.paid_until > now:
        return s.status if s.status in ("trial", "active") else "active"
    return "expired"


def _can_manage_org(current, org_id: uuid.UUID) -> bool:  # type: ignore[no-untyped-def]
    return current.is_platform_admin or OrgRole.contractor_admin in current.roles_in_org(org_id)


async def _org(db: DbSession, current, org_id: uuid.UUID) -> Organization:  # type: ignore[no-untyped-def]
    org = await db.get(Organization, org_id)
    if org is None or org.deleted_at is not None:
        raise Problem(404, "not-found", "Организация не найдена")
    if org.type != OrgType.contractor:
        raise Problem(409, "not-contractor", "CRM подключают подрядчики")
    if not (_can_manage_org(current, org_id) or current.roles_in_org(org_id)):
        raise Problem(403, "forbidden", "Нет доступа к организации")
    return org


async def _crm_state(db: DbSession, org_id: uuid.UUID) -> CrmStateOut:
    sub = (
        await db.execute(select(CrmSubscription).where(CrmSubscription.org_id == org_id))
    ).scalar_one_or_none()
    nadzor = int(
        await db.scalar(
            select(func.count())
            .select_from(RepairObject)
            .where(
                RepairObject.contractor_org_id == org_id,
                RepairObject.work_model == "nadzor",
                RepairObject.deleted_at.is_(None),
            )
        )
        or 0
    )
    if sub is None:
        return CrmStateOut(subscription=None, nadzor_objects=nadzor)
    charges = (
        await db.execute(
            select(PlatformCharge)
            .where(PlatformCharge.subscription_id == sub.id)
            .order_by(PlatformCharge.created_at.desc())
            .limit(24)
        )
    ).scalars()
    return CrmStateOut(
        subscription=CrmOut(
            org_id=sub.org_id,
            plan=sub.plan,
            country=sub.country,
            currency=sub.currency,
            price_minor=sub.price_minor,
            status=_crm_status(sub),
            paid_until=sub.paid_until,
            offer_version=sub.offer_version,
            charges=[charge_out(c) for c in charges],
        ),
        nadzor_objects=nadzor,
    )


@router.get(
    "/organizations/{org_id}/crm", response_model=CrmStateOut, summary="Подписка CRM подрядчика"
)
async def get_crm(org_id: uuid.UUID, current: Auth, db: DbSession) -> CrmStateOut:
    await _org(db, current, org_id)
    return await _crm_state(db, org_id)


@router.post(
    "/organizations/{org_id}/crm",
    response_model=CrmStateOut,
    summary="Подключить или сменить тариф CRM",
)
async def choose_crm(
    org_id: uuid.UUID, body: CrmIn, current: Auth, request: Request, db: DbSession
) -> CrmStateOut:
    await _org(db, current, org_id)
    if not _can_manage_org(current, org_id):
        raise Problem(403, "forbidden", "CRM подключает руководитель подрядчика")
    if not body.accept_offer:
        raise Problem(422, "offer-not-accepted", "Примите условия оферты на CRM")
    cfg = await T.load_config(db)
    sub = (
        await db.execute(
            select(CrmSubscription).where(CrmSubscription.org_id == org_id).with_for_update()
        )
    ).scalar_one_or_none()
    country = _active_country(cfg, body.country or (sub.country if sub else None))
    c = cfg.countries[country]
    price = T.to_minor(getattr(c.crm, body.plan), c.currency)
    now = utcnow()
    if sub is None:
        sub = CrmSubscription(
            org_id=org_id,
            status="trial" if c.crm_trial_days else "expired",
            paid_until=now + timedelta(days=c.crm_trial_days) if c.crm_trial_days else None,
        )
        db.add(sub)
    elif sub.currency != c.currency and _crm_status(sub) != "expired":
        raise Problem(409, "crm-currency", "Сменить страну подписки можно после её окончания")
    old = {"plan": sub.plan, "price_minor": sub.price_minor}
    # Новая цена действует со следующего оплаченного месяца.
    sub.plan = body.plan
    sub.country = country
    sub.currency = c.currency
    sub.price_minor = price
    sub.offer_version = T.CRM_OFFER_VERSION
    sub.offer_accepted_at = now
    sub.offer_accepted_ip = client_ip(request)
    await db.flush()
    audit(
        db,
        entity_type="crm_subscription",
        entity_id=sub.id,
        action="crm.plan_chosen",
        actor_id=current.id,
        ip=client_ip(request),
        old=old,
        new={"plan": body.plan, "price_minor": price, "currency": c.currency},
    )
    await db.commit()
    return await _crm_state(db, org_id)


@router.post(
    "/organizations/{org_id}/crm/pay",
    response_model=ChargeOut,
    status_code=201,
    summary="Оплатить месяц CRM",
)
async def pay_crm(org_id: uuid.UUID, current: Auth, request: Request, db: DbSession) -> ChargeOut:
    org = await _org(db, current, org_id)
    if not _can_manage_org(current, org_id):
        raise Problem(403, "forbidden", "CRM оплачивает руководитель подрядчика")
    sub = (
        await db.execute(
            select(CrmSubscription).where(CrmSubscription.org_id == org_id).with_for_update()
        )
    ).scalar_one_or_none()
    if sub is None:
        raise Problem(409, "no-subscription", "Сначала выберите тариф CRM")
    if sub.currency != "RUB" and (await pay_terminal.charge_bank(db)).name == "tbank":
        raise Problem(409, "currency-not-supported", "Оплата в этой валюте пока не подключена")
    paid = int(
        await db.scalar(
            select(func.count())
            .select_from(PlatformCharge)
            .where(PlatformCharge.subscription_id == sub.id, PlatformCharge.status == "paid")
        )
        or 0
    )
    cfg = await T.load_config(db)
    vat = float(cfg.countries[sub.country].crm_vat_pct) if sub.country in cfg.countries else 0.0
    name = f"Подписка CRM «{PLAN_RU[sub.plan]}», 1 месяц"
    charge = await _open_charge(
        db,
        kind="crm",
        amount_minor=sub.price_minor,
        currency=sub.currency,
        purpose=f"{name}. {org.legal_name}",
        item_name=name,
        vat_pct=vat,
        period=paid + 1,
        payer=current.user,
        subscription_id=sub.id,
        org_id=org_id,
    )
    audit(
        db,
        entity_type="platform_charge",
        entity_id=charge.id,
        action="charge.created",
        actor_id=current.id,
        ip=client_ip(request),
        new={"kind": "crm", "amount_minor": sub.price_minor, "currency": sub.currency},
    )
    await db.commit()
    return charge_out(charge)


# ---------- оплата услуг платформы ----------


async def apply_charge_event(db: DbSession, event: BankEvent) -> PlatformCharge | None:
    """Итог оплаты услуги платформы. None — это не оплата услуги (платёж безопасной сделки)."""
    from app.models import SupervisionPlan

    charge = await db.get(PlatformCharge, event.payment_id, with_for_update=True)
    if charge is None:
        return None
    payload = dict(charge.bank_payload or {})
    if any(e.get("id") == event.event_id for e in payload.get("events", [])):
        return charge
    payload.setdefault("events", []).append({"id": event.event_id, "status": event.status})
    if event.store:
        payload["bank"] = {**payload.get("bank", {}), **event.store}
    charge.bank_payload = payload
    if event.status == "held" and charge.status in ("pending", "failed"):
        charge.status = "paid"
        charge.paid_at = utcnow()
        if charge.kind == "visits" and charge.supervision_id:
            plan = await db.get(SupervisionPlan, charge.supervision_id, with_for_update=True)
            assert plan is not None
            plan.visits_included += charge.visits or 0
            obj = await db.get(RepairObject, plan.object_id)
            if obj is not None:
                staff = await notes.platform_staff_ids(db, [OrgRole.platform_admin])
                notes.notify(
                    db,
                    staff,
                    "nadzor_paid",
                    amount=money_text(charge.amount_minor, charge.currency),
                    address=obj.address_text,
                    url=notes.url(f"/objects/{obj.id}#services"),
                )
        elif charge.supervision_id:
            plan = await db.get(SupervisionPlan, charge.supervision_id, with_for_update=True)
            assert plan is not None
            plan.paid_minor += charge.amount_minor
            plan.status = "paid" if plan.paid_minor >= plan.total_minor else "active"
            obj = await db.get(RepairObject, plan.object_id)
            if obj is not None and charge.period == 1:
                staff = await notes.platform_staff_ids(db, [OrgRole.platform_admin])
                notes.notify(
                    db,
                    staff,
                    "nadzor_paid",
                    amount=money_text(charge.amount_minor, charge.currency),
                    address=obj.address_text,
                    url=notes.url(f"/objects/{obj.id}#services"),
                )
        elif charge.kind == "design":
            # Пакет дизайна: варианты, картинки и правки прибавляются к лимитам объекта.
            from app.modules.design import packs as design_packs

            await design_packs.on_charge(db, charge, "paid")
        elif charge.subscription_id:
            sub = await db.get(CrmSubscription, charge.subscription_id, with_for_update=True)
            assert sub is not None
            start = max(sub.paid_until or charge.paid_at, charge.paid_at)
            sub.paid_until = start + CRM_MONTH
            sub.status = "active"
            notes.notify(
                db,
                [charge.payer_id],
                "crm_paid",
                until=sub.paid_until.astimezone(notes.MSK).strftime("%d.%m.%Y"),
                url=notes.url("/cabinet#crm"),
            )
        # Партнёрская программа: процент тому, кто привёл клиента (только с услуг платформы).
        if charge.kind != "test":  # проверочный платёж администратора
            await partners.accrue(db, charge)
        audit(
            db,
            entity_type="platform_charge",
            entity_id=charge.id,
            action="charge.paid",
            actor_id=None,
            is_system=True,
            new={"amount_minor": charge.amount_minor, "currency": charge.currency},
        )
    elif event.status == "failed" and charge.status == "pending":
        charge.status = "failed"
        if charge.kind == "design":
            from app.modules.design import packs as design_packs

            await design_packs.on_charge(db, charge, "failed")
    elif event.status == "refunded" and charge.status == "paid":
        charge.status = "refunded"
        if charge.kind != "test":
            await partners.reverse(db, charge, "Клиенту вернули оплату")
        if charge.kind == "design":
            from app.modules.design import packs as design_packs

            await design_packs.on_charge(db, charge, "refunded")
        if charge.kind == "visits" and charge.supervision_id:
            plan = await db.get(SupervisionPlan, charge.supervision_id, with_for_update=True)
            if plan is not None:
                plan.visits_included = max(0, plan.visits_included - (charge.visits or 0))
        elif charge.supervision_id:
            plan = await db.get(SupervisionPlan, charge.supervision_id, with_for_update=True)
            if plan is not None:
                plan.paid_minor = max(0, plan.paid_minor - charge.amount_minor)
                plan.status = "active" if plan.paid_minor else "new"
    return charge


async def _charge_access(db: DbSession, current, charge_id: uuid.UUID) -> PlatformCharge:  # type: ignore[no-untyped-def]
    charge = await db.get(PlatformCharge, charge_id)
    if charge is None:
        raise Problem(404, "not-found", "Платёж не найден")
    if not (charge.payer_id == current.id or current.is_platform_admin):
        if charge.org_id and _can_manage_org(current, charge.org_id):
            return charge
        raise Problem(404, "not-found", "Платёж не найден")
    return charge


@router.get("/charges/{charge_id}", response_model=ChargeOut, summary="Оплата услуги платформы")
async def get_charge(charge_id: uuid.UUID, current: Auth, db: DbSession) -> ChargeOut:
    return charge_out(await _charge_access(db, current, charge_id))


@router.post(
    "/charges/{charge_id}/check",
    response_model=ChargeOut,
    summary="Проверить оплату услуги в банке",
)
async def check_charge(charge_id: uuid.UUID, current: Auth, db: DbSession) -> ChargeOut:
    """Человек вернулся из банка, а уведомление ещё не пришло (или не дошло): спрашиваем
    статус у Т-Банка сами. Итог тот же, что от уведомления, повтор ничего не меняет."""
    from app.modules.payments.tbank import TBankError, pay_event

    charge = await _charge_access(db, current, charge_id)
    meta = charge.bank_payload or {}
    if charge.status != "pending" or not charge.bank_op_id:
        return charge_out(charge)
    bank = await pay_terminal.gateway_for_check(db, meta.get("terminal"))
    if bank is None:
        return charge_out(charge)
    try:
        status = await bank.get_state(charge.bank_op_id)
    except TBankError:
        return charge_out(charge)
    event = pay_event(charge.id, charge.bank_op_id, status, {})
    if event is not None:
        charge = await apply_charge_event(db, event) or charge
        await db.commit()
    return charge_out(charge)


@router.post(
    "/fake-bank/charges/{charge_id}/pay",
    response_model=ChargeOut,
    summary="Тестовая оплата услуги (только имитация банка)",
)
async def fake_pay_charge(
    charge_id: uuid.UUID, body: FakePayIn, current: Auth, db: DbSession
) -> ChargeOut:
    charge = await _charge_access(db, current, charge_id)
    if (charge.bank_payload or {}).get("gateway", get_bank().name) != "fake":
        raise Problem(404, "not-found", "Не найдено")
    if charge.payer_id != current.id:
        raise Problem(403, "forbidden", "Оплачивает тот, кто выставил счёт")
    event = BankEvent(
        event_id=f"fake-charge-{charge.id}",
        payment_id=charge.id,
        status="held" if body.success else "failed",
    )
    result = await apply_charge_event(db, event)
    assert result is not None
    await db.commit()
    return charge_out(result)
