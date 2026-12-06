"""Из дизайна — в дело: бригады с ценами, смета на утверждение и корзина материалов.

Путь заказчика без обрывов:

1. Дизайн-проект считает оценку. Работы — по прайсу выбранной бригады (или подрядчика объекта),
   материалы — по ценам магазинов из каталога отделки.
2. «Сравнить бригады» показывает, во сколько обойдутся работы у каждой проверенной бригады,
   загрузившей прайс.
3. «Собрать смету и корзину» создаёт предварительную смету (сразу видна заказчику, утверждается
   кодом из СМС) и корзину материалов. Корзину проверяет менеджер закупок: наличие и цены у
   магазина, — и отправляет заказчику на подтверждение и оплату в резерв.
"""

import uuid
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import ObjectAccess
from app.core.ids import uuid7
from app.core.security import utcnow
from app.models import (
    DesignProject,
    Estimate,
    EstimateItem,
    Organization,
    Payment,
    PriceItem,
    PurchaseOrder,
    PurchaseOrderItem,
)
from app.models.enums import (
    EstimateItemCategory,
    EstimateType,
    ObjectStatus,
    OrgRole,
    OrgType,
    PaymentStatus,
    PurchaseOrderStatus,
)
from app.modules.catalog.pricelists import org_name
from app.modules.design import service
from app.modules.estimates import service as estimates
from app.modules.notifications import service as notes

_PO = PurchaseOrderStatus
PRELIMINARY_OPEN = {ObjectStatus.draft, ObjectStatus.survey, ObjectStatus.estimating}
# Корзину по прежнему дизайну можно пересобрать, только пока она у менеджера или отклонена.
ORDER_REBUILD = {_PO.draft}
ORDER_REPLACE = {_PO.rejected, _PO.expired}
MAX_BRIGADES = 20


def pricing_org(p: DesignProject, access: ObjectAccess) -> uuid.UUID | None:
    """Чей прайс работ: подрядчик объекта, если он уже есть, иначе выбор заказчика."""
    return access.obj.contractor_org_id or p.pricing_org_id


async def priced_brigades(db: AsyncSession) -> list[Organization]:
    """Проверенные подрядчики с загруженным прайсом."""
    with_prices = (
        select(PriceItem.org_id)
        .where(PriceItem.org_id.is_not(None), PriceItem.is_active.is_(True))
        .group_by(PriceItem.org_id)
    )
    rows = await db.execute(
        select(Organization)
        .where(
            Organization.id.in_(with_prices),
            Organization.type == OrgType.contractor,
            Organization.verified_at.is_not(None),
            Organization.deleted_at.is_(None),
        )
        .order_by(Organization.rating.desc().nulls_last(), Organization.legal_name)
        .limit(MAX_BRIGADES)
    )
    return list(rows.scalars())


@dataclass
class BrigadeOffer:
    org_id: uuid.UUID
    name: str
    rating: float | None
    works_kop: int
    total_kop: int
    covered: int  # сколько работ по прайсу бригады
    works_total: int


async def compare(db: AsyncSession, p: DesignProject) -> list[BrigadeOffer]:
    out: list[BrigadeOffer] = []
    for org in await priced_brigades(db):
        est = await service.estimate(db, p, org.id)
        out.append(
            BrigadeOffer(
                org_id=org.id,
                name=await org_name(db, org),
                rating=float(org.rating) if org.rating is not None else None,
                works_kop=est.works_kop,
                total_kop=est.total_kop,
                covered=est.works_by_brigade,
                works_total=est.works_total,
            )
        )
    # Сначала бригады, у которых в прайсе есть все работы, потом дешевле.
    out.sort(key=lambda b: (b.covered < b.works_total, b.works_kop))
    return out


@dataclass
class HandoffResult:
    estimate_id: uuid.UUID | None = None
    order_id: uuid.UUID | None = None
    notes: list[str] = field(default_factory=list)


def _q(x: float) -> Decimal:
    return Decimal(str(round(x, 3)))


async def _make_estimate(
    db: AsyncSession, p: DesignProject, access: ObjectAccess, est: service.Estimate, user: uuid.UUID
) -> tuple[Estimate | None, str | None]:
    obj = access.obj
    if obj.status not in PRELIMINARY_OPEN:
        return None, (
            "Предварительную смету уже не собираем: по объекту идёт полная смета или работы. "
            "Изменения дизайна передадим подрядчику через смету новой версии."
        )
    latest = await estimates.latest_version(db, obj.id, EstimateType.preliminary)
    if latest is not None and latest.submitted_at is None:
        return None, (
            "Подрядчик сейчас готовит свою предварительную смету — дождитесь её, "
            "корзину материалов собрали."
        )
    e = Estimate(
        id=uuid7(),
        object_id=obj.id,
        type=EstimateType.preliminary,
        version=(latest.version + 1) if latest else 1,
        created_by=user,
    )
    db.add(e)
    await db.flush()
    seq = 1
    for line in est.lines:
        qty = line.billed_qty if line.kind == "material" and line.billed_qty else line.qty
        if qty <= 0:
            continue
        db.add(
            EstimateItem(
                estimate_id=e.id,
                seq=seq,
                room=line.room[:100] if line.room else None,
                category=(
                    EstimateItemCategory.material
                    if line.kind == "material"
                    else EstimateItemCategory.work
                ),
                title=line.title[:500],
                unit=line.unit[:20],
                qty=_q(qty),
                unit_price_kop=line.unit_price_kop,
                sku_id=line.sku[:100] if line.sku else None,
            )
        )
        seq += 1
    await db.flush()
    await estimates.recalc_totals(db, e)
    # Смету собрала платформа по выбору заказчика — она сразу видна ему для утверждения.
    e.submitted_at = utcnow()
    return e, None


@dataclass
class _CartLine:
    title: str
    sku: str | None
    qty: float
    price_kop: int


def _cart(est: service.Estimate) -> list[_CartLine]:
    """Материалы для корзины — целыми упаковками, как их продаёт магазин.

    Одинаковые позиции из разных комнат складываем."""
    agg: dict[str, _CartLine] = {}
    for line in est.lines:
        if line.kind != "material":
            continue
        title = line.title
        if line.group == "finish" and ": " in title:
            title = title.split(": ", 1)[1]  # «Пол: Ламинат …» → «Ламинат …»
        if line.packs and line.billed_qty and abs(line.billed_qty - line.packs) > 1e-6:
            # 23,43 м² ламината → 11 упаковок по 2,13 м² по цене упаковки.
            pack = line.billed_qty / line.packs
            qty = float(line.packs)
            price = round(pack * line.unit_price_kop)
            title = f"{title}, {line.pack_title}" if line.pack_title else title
        else:
            qty = line.billed_qty or line.qty
            price = line.unit_price_kop
        if qty <= 0:
            continue
        # Двери одной модели, но разной ширины — разные позиции корзины.
        key = f"{line.material_id or ''}|{title}"
        if key in agg:
            agg[key].qty += qty
        else:
            agg[key] = _CartLine(title, line.sku, qty, price)
    return list(agg.values())


async def _make_order(
    db: AsyncSession, p: DesignProject, access: ObjectAccess, est: service.Estimate, user: uuid.UUID
) -> tuple[PurchaseOrder | None, str | None]:
    prev = await db.get(PurchaseOrder, p.order_id, with_for_update=True) if p.order_id else None
    if prev is not None and prev.status not in ORDER_REBUILD | ORDER_REPLACE:
        if prev.status == _PO.proposed:
            return None, (
                "Прежняя корзина ждёт вашего подтверждения. Если состав изменился, "
                "откажитесь от неё "
                "в разделе «Материалы» и соберите заново."
            )
        return None, (
            "Материалы по прежней версии дизайна уже оплачены. Что докупить, подскажет менеджер "
            "закупок — напишите ему на странице объекта."
        )
    items = _cart(est)
    if not items:
        return None, "В дизайне нет материалов для корзины."
    order = prev if prev is not None and prev.status == _PO.draft else None
    if order is None:
        order = PurchaseOrder(
            id=uuid7(), object_id=access.obj.id, created_by=user, status=_PO.draft
        )
        db.add(order)
        await db.flush()
    else:
        for old in (
            await db.execute(
                select(PurchaseOrderItem).where(PurchaseOrderItem.order_id == order.id)
            )
        ).scalars():
            await db.delete(old)
    total = 0
    for it in items:
        qty = _q(it.qty)
        db.add(
            PurchaseOrderItem(
                order_id=order.id,
                title=it.title[:500],
                sku=it.sku[:100] if it.sku else None,
                qty=qty,
                unit_price_kop=it.price_kop,
            )
        )
        total += int((qty * it.price_kop).to_integral_value(rounding=ROUND_HALF_UP))
    order.total_kop = total
    # Пока менеджер не уточнил цену у магазина, считаем, что платим магазину розничную цену.
    order.supplier_cost_kop = total
    order.platform_fee_kop = 0
    stores = sorted({line.store for line in est.lines if line.store})
    order.comment = f"Собрано заказчиком из дизайн-проекта, версия {p.version}." + (
        f" Магазины: {', '.join(stores)}." if stores else ""
    )
    return order, None


async def handoff(
    db: AsyncSession,
    p: DesignProject,
    access: ObjectAccess,
    user: uuid.UUID,
    *,
    want_estimate: bool = True,
    want_order: bool = True,
) -> HandoffResult:
    org_id = pricing_org(p, access)
    est = await service.estimate(db, p, org_id)
    res = HandoffResult()
    if want_estimate:
        e, note = await _make_estimate(db, p, access, est, user)
        if e is not None:
            res.estimate_id = p.estimate_id = e.id
        if note:
            res.notes.append(note)
    if want_order:
        order, note = await _make_order(db, p, access, est, user)
        if order is not None:
            res.order_id = p.order_id = order.id
            staff = await notes.platform_staff_ids(db, [OrgRole.procurement_manager])
            notes.notify(
                db,
                staff,
                "design_order",
                amount=notes.rub(order.total_kop),
                url=notes.url("/procurement"),
            )
        if note:
            res.notes.append(note)
    if res.estimate_id or res.order_id:
        p.handoff_version, p.handoff_at, p.handoff_org_id = p.version, utcnow(), org_id
    return res


@dataclass
class HandoffState:
    version: int | None
    at: object | None
    stale: bool
    estimate_id: uuid.UUID | None
    estimate_status: str | None
    estimate_total_kop: int | None
    order_id: uuid.UUID | None
    order_status: str | None
    order_total_kop: int | None


async def state(db: AsyncSession, p: DesignProject, access: ObjectAccess) -> HandoffState:
    e = await db.get(Estimate, p.estimate_id) if p.estimate_id else None
    if e is not None and e.deleted_at is not None:
        e = None
    o = await db.get(PurchaseOrder, p.order_id) if p.order_id else None
    stale = p.handoff_version is not None and (
        p.handoff_version != p.version or p.handoff_org_id != pricing_org(p, access)
    )
    return HandoffState(
        version=p.handoff_version,
        at=p.handoff_at,
        stale=stale,
        estimate_id=e.id if e else None,
        estimate_status=estimates.estimate_status(e) if e else None,
        estimate_total_kop=(e.total_work_kop + e.total_material_kop + e.reserve_kop) if e else None,
        order_id=o.id if o else None,
        order_status=(await _order_state(db, o)) if o else None,
        order_total_kop=o.total_kop if o else None,
    )


async def _order_state(db: AsyncSession, o: PurchaseOrder) -> str:
    """Статус корзины для заказчика: подтверждённая и оплаченная в резерв — это «paid».

    Иначе после оплаты дизайн-проект продолжал просить «оплатите корзину».
    """
    if o.status == PurchaseOrderStatus.confirmed:
        held = await db.scalar(
            select(func.count())
            .select_from(Payment)
            .where(Payment.purchase_order_id == o.id, Payment.status == PaymentStatus.held)
        )
        if held:
            return "paid"
    return o.status.value


async def brigade_has_prices(db: AsyncSession, org_id: uuid.UUID) -> bool:
    n = await db.scalar(
        select(func.count())
        .select_from(PriceItem)
        .where(PriceItem.org_id == org_id, PriceItem.is_active.is_(True))
    )
    return bool(n)
