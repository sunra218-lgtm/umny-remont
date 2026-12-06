"""«Купил сам» и «Найти дешевле» (docs/purchases.md).

Купил сам: заказчик или строитель покупает материалы по смете сам и вносит покупку на объект:
фото кассового чека или накладной, магазин, дату и позиции. Каждую позицию можно привязать к
строке сметы — на объекте видно «по смете / куплено / осталось». Деньги через платформу не идут.

Найти дешевле: для строки сметы ищем тот же товар во всех подключённых магазинах (фиды YML и
Excel/CSV, docs/design.md) и показываем цены от дешёвой к дорогой, плюс ссылки на поиск в
Яндекс Маркете, Ozon и WB (адреса меняются в админке, туда можно вписать партнёрские ссылки).

Обе функции включаются и выключаются в админке (purchases/config.py).
"""

import asyncio
import contextlib
import json
import re
import uuid
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal
from urllib.parse import quote_plus

from fastapi import APIRouter, File, Form, Request, UploadFile
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import ObjectAccess, load_object
from app.core.audit import audit
from app.core.config import get_settings
from app.core.deps import Auth, CurrentUser, DbSession, client_ip
from app.core.ids import uuid7
from app.core.problems import Problem
from app.core.security import utcnow
from app.core.storage import get_storage, signed_file_url
from app.models import (
    DesignMaterial,
    Estimate,
    EstimateItem,
    OwnPurchase,
    OwnPurchaseItem,
    User,
)
from app.models.enums import EstimateItemCategory, ObjectStatus
from app.modules.field.antifraud import NotAnImage, inspect_image
from app.modules.purchases import config as cfg_mod

router = APIRouter(tags=["purchases"])

CLOSED_OBJECT = {ObjectStatus.cancelled}
# Автор может удалить свою покупку в течение 7 дней (ошибся, внёс дважды); потом — только админ.
DELETE_WINDOW_DAYS = 7
DOC_KINDS = {"receipt", "invoice", "other"}


# ---------- схемы ----------


class PurchaseItemIn(BaseModel):
    estimate_item_id: uuid.UUID | None = None
    title: str | None = Field(default=None, max_length=500)
    unit: str | None = Field(default=None, max_length=20)
    qty: Decimal = Field(gt=0, le=Decimal("1000000"))
    unit_price_kop: int = Field(ge=0, le=10_000_000_000)


class PurchaseIn(BaseModel):
    store: str = Field(min_length=1, max_length=200)
    purchased_on: date | None = None
    doc_kind: str = "receipt"
    # Строка из QR-кода кассового чека (t=…&s=…&fn=…&i=…&fp=…&n=…), если удалось прочитать.
    qr: str | None = Field(default=None, max_length=500)
    total_kop: int | None = Field(default=None, ge=0, le=10_000_000_000)
    note: str | None = Field(default=None, max_length=2000)
    items: list[PurchaseItemIn] = Field(default_factory=list, max_length=200)


class PurchaseItemOut(BaseModel):
    id: uuid.UUID
    estimate_item_id: uuid.UUID | None
    title: str
    unit: str
    qty: Decimal
    unit_price_kop: int
    total_kop: int


class PurchaseOut(BaseModel):
    id: uuid.UUID
    store: str
    purchased_on: date
    doc_kind: str
    total_kop: int
    doc_url: str | None
    doc_is_pdf: bool
    by_receipt_qr: bool
    note: str | None
    author_name: str | None
    created_at: datetime
    items: list[PurchaseItemOut]
    can_delete: bool


class PlanLineOut(BaseModel):
    estimate_item_id: uuid.UUID
    title: str
    unit: str
    room: str | None
    qty: Decimal
    unit_price_kop: int
    total_kop: int
    bought_qty: Decimal
    bought_kop: int
    left_qty: Decimal


class OwnPurchasesOut(BaseModel):
    own_enabled: bool
    search_enabled: bool
    can_add: bool
    estimate_id: uuid.UUID | None
    estimate_title: str | None
    plan: list[PlanLineOut]
    purchases: list[PurchaseOut]
    plan_total_kop: int
    bought_in_plan_kop: int
    bought_total_kop: int


class OfferOut(BaseModel):
    title: str
    store: str
    price_kop: int
    unit: str
    url: str | None
    image_url: str | None
    in_stock: bool
    cheaper_by_kop: int


class LinkOut(BaseModel):
    title: str
    url: str


class PriceSearchOut(BaseModel):
    query: str
    unit: str | None
    estimate_price_kop: int | None
    offers: list[OfferOut]
    links: list[LinkOut]


# ---------- общее ----------


def _total(qty: Decimal, price: int) -> int:
    return int((qty * price).quantize(Decimal(1), rounding=ROUND_HALF_UP))


def can_add(access: ObjectAccess) -> bool:
    return bool(
        access.is_customer or access.is_admin or access.contractor_roles or access.assignment_roles
    )


async def current_estimate(db: AsyncSession, object_id: uuid.UUID) -> Estimate | None:
    """Смета, по которой считаем «куплено/осталось»: утверждённая, иначе отправленная
    заказчику, иначе самая свежая."""
    rows = (
        (
            await db.execute(
                select(Estimate)
                .where(Estimate.object_id == object_id, Estimate.deleted_at.is_(None))
                .order_by(Estimate.created_at.desc())
            )
        )
        .scalars()
        .all()
    )
    for pick in (
        lambda e: e.approved_at is not None,
        lambda e: e.submitted_at is not None,
        lambda e: True,
    ):
        found = [e for e in rows if pick(e)]
        if found:
            return found[0]
    return None


def _norm(title: str) -> str:
    return re.sub(r"\s+", " ", title.lower().replace("ё", "е")).strip()


def parse_receipt_qr(raw: str) -> dict[str, str]:
    """Разбирает строку QR-кода кассового чека РФ. Пример: t=20261206T1012&s=1234.50&fn=…"""
    parts: dict[str, str] = {}
    for chunk in raw.strip().split("&"):
        if "=" in chunk:
            k, v = chunk.split("=", 1)
            parts[k.strip().lower()] = v.strip()
    if not {"t", "s", "fn", "i", "fp"} <= parts.keys():
        raise Problem(422, "bad-qr", "Это не QR-код кассового чека")
    if not re.fullmatch(r"\d{8}T\d{4,6}", parts["t"]) or not re.fullmatch(
        r"\d+(\.\d{1,2})?", parts["s"]
    ):
        raise Problem(422, "bad-qr", "Не удалось прочитать дату или сумму в QR-коде чека")
    return {k: parts[k] for k in ("t", "s", "fn", "i", "fp", "n") if k in parts}


def _qr_date(t: str) -> date:
    try:
        return date(int(t[:4]), int(t[4:6]), int(t[6:8]))
    except ValueError:
        raise Problem(422, "bad-qr", "В QR-коде чека неверная дата") from None


def _qr_kop(s: str) -> int:
    return int((Decimal(s) * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP))


async def _purchase_out(
    db: AsyncSession,
    p: OwnPurchase,
    viewer: CurrentUser,
    access: ObjectAccess,
    items: list[OwnPurchaseItem],
) -> PurchaseOut:
    author = await db.get(User, p.created_by)
    fresh = (utcnow() - p.created_at).days < DELETE_WINDOW_DAYS
    return PurchaseOut(
        id=p.id,
        store=p.store,
        purchased_on=p.purchased_on,
        doc_kind=p.doc_kind,
        total_kop=p.total_kop,
        doc_url=signed_file_url("receipt", p.id, viewer.id) if p.doc_key else None,
        doc_is_pdf=p.doc_type == "application/pdf",
        by_receipt_qr=p.fiscal is not None,
        note=p.note,
        author_name=author.full_name if author else None,
        created_at=p.created_at,
        items=[
            PurchaseItemOut(
                id=i.id,
                estimate_item_id=i.estimate_item_id,
                title=i.title,
                unit=i.unit,
                qty=i.qty,
                unit_price_kop=i.unit_price_kop,
                total_kop=_total(i.qty, i.unit_price_kop),
            )
            for i in items
        ],
        can_delete=access.is_admin or (p.created_by == viewer.id and fresh),
    )


# ---------- «Купил сам» ----------


@router.get(
    "/objects/{object_id}/own-purchases",
    response_model=OwnPurchasesOut,
    summary="Покупки «Купил сам» и сводка «по смете / куплено / осталось»",
)
async def list_own_purchases(object_id: uuid.UUID, current: Auth, db: DbSession) -> OwnPurchasesOut:
    access = await load_object(db, current, object_id)
    cfg = await cfg_mod.load(db)
    est = await current_estimate(db, object_id)
    lines: list[EstimateItem] = []
    if est is not None:
        lines = list(
            (
                await db.execute(
                    select(EstimateItem)
                    .where(
                        EstimateItem.estimate_id == est.id,
                        EstimateItem.category == EstimateItemCategory.material,
                    )
                    .order_by(EstimateItem.seq, EstimateItem.title)
                )
            ).scalars()
        )
    purchases = list(
        (
            await db.execute(
                select(OwnPurchase)
                .where(OwnPurchase.object_id == object_id)
                .order_by(OwnPurchase.purchased_on.desc(), OwnPurchase.created_at.desc())
            )
        ).scalars()
    )
    items_by: dict[uuid.UUID, list[OwnPurchaseItem]] = {p.id: [] for p in purchases}
    if purchases:
        for it in (
            await db.execute(
                select(OwnPurchaseItem)
                .where(OwnPurchaseItem.purchase_id.in_(list(items_by)))
                .order_by(OwnPurchaseItem.seq)
            )
        ).scalars():
            items_by[it.purchase_id].append(it)

    # Покупка привязана к строке сметы; если смету пересобрали (новая версия), строку
    # находим по артикулу или названию — так покупки не «теряются» между версиями.
    by_id = {line.id: line for line in lines}
    by_sku = {line.sku_id: line for line in lines if line.sku_id}
    by_title = {_norm(line.title): line for line in lines}
    bought_qty: dict[uuid.UUID, Decimal] = {line.id: Decimal(0) for line in lines}
    bought_kop: dict[uuid.UUID, int] = {line.id: 0 for line in lines}
    in_plan = 0
    for its in items_by.values():
        for it in its:
            line = (by_id.get(it.estimate_item_id) if it.estimate_item_id else None) or (
                by_sku.get(it.sku) if it.sku else None
            )
            if line is None and it.estimate_item_id:
                line = by_title.get(_norm(it.title))
            if line is None:
                continue
            total = _total(it.qty, it.unit_price_kop)
            bought_qty[line.id] += it.qty
            bought_kop[line.id] += total
            in_plan += total

    plan = [
        PlanLineOut(
            estimate_item_id=line.id,
            title=line.title,
            unit=line.unit,
            room=line.room,
            qty=line.qty,
            unit_price_kop=line.unit_price_kop,
            total_kop=_total(line.qty, line.unit_price_kop),
            bought_qty=bought_qty[line.id],
            bought_kop=bought_kop[line.id],
            left_qty=max(Decimal("0.000"), line.qty - bought_qty[line.id]),
        )
        for line in lines
    ]
    est_title = None
    if est is not None:
        kind = "Предварительная" if est.type.value == "preliminary" else "Полная"
        est_title = f"{kind} смета, версия {est.version}"
    return OwnPurchasesOut(
        own_enabled=cfg.own_enabled,
        search_enabled=cfg.search_enabled,
        can_add=cfg.own_enabled and can_add(access) and access.obj.status not in CLOSED_OBJECT,
        estimate_id=est.id if est else None,
        estimate_title=est_title,
        plan=plan,
        purchases=[await _purchase_out(db, p, current, access, items_by[p.id]) for p in purchases],
        plan_total_kop=sum(p.total_kop for p in plan),
        bought_in_plan_kop=in_plan,
        bought_total_kop=sum(p.total_kop for p in purchases),
    )


async def _read_doc(doc: UploadFile) -> tuple[bytes, str, str]:
    """Фото чека/накладной или PDF. Возвращает (данные, content-type, расширение)."""
    s = get_settings()
    limit = max(s.max_photo_bytes, 10 * 1024 * 1024)
    data = await doc.read(limit + 1)
    if len(data) > limit:
        raise Problem(413, "file-too-large", "Файл слишком большой")
    if data[:5] == b"%PDF-":
        return data, "application/pdf", "pdf"
    try:
        info = await asyncio.to_thread(inspect_image, data)
    except NotAnImage as exc:
        raise Problem(422, "not-an-image", str(exc)) from None
    return data, info.content_type, info.ext


@router.post(
    "/objects/{object_id}/own-purchases",
    response_model=PurchaseOut,
    status_code=201,
    summary="Внести покупку: фото чека или накладной и позиции",
)
async def create_own_purchase(
    object_id: uuid.UUID,
    current: Auth,
    request: Request,
    db: DbSession,
    data: str = Form(max_length=100_000),
    doc: UploadFile | None = File(default=None),
) -> PurchaseOut:
    access = await load_object(db, current, object_id)
    cfg = await cfg_mod.load(db)
    if not cfg.own_enabled:
        raise Problem(409, "feature-off", "Функция «Купил сам» выключена администратором")
    if not can_add(access):
        raise Problem(403, "forbidden", "Покупки вносят заказчик и строители объекта")
    if access.obj.status in CLOSED_OBJECT:
        raise Problem(409, "object-closed", "Объект закрыт")
    try:
        body = PurchaseIn.model_validate(json.loads(data))
    except (ValueError, ValidationError) as exc:
        raise Problem(422, "bad-purchase", "Проверьте поля покупки", str(exc)[:300]) from None
    if body.doc_kind not in DOC_KINDS:
        raise Problem(422, "bad-purchase", "Неизвестный вид документа")

    fiscal = parse_receipt_qr(body.qr) if body.qr else None
    if fiscal is not None:
        dup = (
            await db.execute(
                select(OwnPurchase.id).where(
                    OwnPurchase.object_id == object_id,
                    OwnPurchase.fiscal["fn"].astext == fiscal["fn"],
                    OwnPurchase.fiscal["i"].astext == fiscal["i"],
                    OwnPurchase.fiscal["fp"].astext == fiscal["fp"],
                )
            )
        ).first()
        if dup:
            raise Problem(409, "duplicate-receipt", "Этот чек уже внесён на объект")
    if doc is None or not doc.filename:
        if fiscal is None:
            raise Problem(422, "no-document", "Приложите фото чека или накладной")

    # Позиции: привязанные к смете берут название и единицу из сметы.
    est = await current_estimate(db, object_id)
    items: list[OwnPurchaseItem] = []
    for n, it in enumerate(body.items):
        title, unit, sku = (it.title or "").strip(), (it.unit or "").strip(), None
        if it.estimate_item_id is not None:
            line = await db.get(EstimateItem, it.estimate_item_id)
            if line is None or est is None or line.estimate_id != est.id:
                raise Problem(404, "not-found", "Строка сметы не найдена")
            title, unit, sku = title or line.title, unit or line.unit, line.sku_id
        if not title:
            raise Problem(422, "bad-purchase", "У позиции нет названия")
        items.append(
            OwnPurchaseItem(
                id=uuid7(),
                estimate_item_id=it.estimate_item_id,
                title=title[:500],
                sku=sku,
                unit=(unit or "шт")[:20],
                qty=it.qty,
                unit_price_kop=it.unit_price_kop,
                seq=n,
            )
        )
    items_total = sum(_total(i.qty, i.unit_price_kop) for i in items)
    if fiscal is not None:
        total = _qr_kop(fiscal["s"])
        purchased_on = body.purchased_on or _qr_date(fiscal["t"])
    else:
        total = body.total_kop if body.total_kop is not None else items_total
        purchased_on = body.purchased_on or utcnow().date()
    if total <= 0:
        raise Problem(422, "bad-purchase", "Укажите сумму покупки или позиции с ценами")

    p = OwnPurchase(
        id=uuid7(),
        object_id=object_id,
        created_by=current.id,
        store=body.store.strip(),
        purchased_on=purchased_on,
        doc_kind="receipt" if fiscal else body.doc_kind,
        total_kop=total,
        fiscal=fiscal,
        note=(body.note or "").strip() or None,
    )
    if doc is not None and doc.filename:
        raw, ctype, ext = await _read_doc(doc)
        p.doc_key = f"receipts/{object_id}/{p.id}.{ext}"
        p.doc_type = ctype
        await get_storage().put(p.doc_key, raw, ctype)
    db.add(p)
    await db.flush()
    for i in items:
        i.purchase_id = p.id
        db.add(i)
    audit(
        db,
        entity_type="own_purchase",
        entity_id=p.id,
        action="own_purchase.created",
        actor_id=current.id,
        ip=client_ip(request),
        new={"store": p.store, "total_kop": total, "items": len(items), "qr": bool(fiscal)},
    )
    await db.commit()
    await db.refresh(p)
    return await _purchase_out(db, p, current, access, items)


@router.delete(
    "/own-purchases/{purchase_id}", status_code=204, summary="Удалить покупку «Купил сам»"
)
async def delete_own_purchase(
    purchase_id: uuid.UUID, current: Auth, request: Request, db: DbSession
) -> None:
    p = await db.get(OwnPurchase, purchase_id)
    if p is None:
        raise Problem(404, "not-found", "Покупка не найдена")
    access = await load_object(db, current, p.object_id)
    fresh = (utcnow() - p.created_at).days < DELETE_WINDOW_DAYS
    if not (access.is_admin or (p.created_by == current.id and fresh)):
        raise Problem(403, "forbidden", "Удалить покупку может автор в течение 7 дней")
    await db.execute(delete(OwnPurchaseItem).where(OwnPurchaseItem.purchase_id == p.id))
    audit(
        db,
        entity_type="own_purchase",
        entity_id=p.id,
        action="own_purchase.deleted",
        actor_id=current.id,
        ip=client_ip(request),
        old={"store": p.store, "total_kop": p.total_kop},
    )
    if p.doc_key:
        # Файл без записи не страшен: запись удаляем, даже если хранилище не ответило.
        with contextlib.suppress(Exception):
            await get_storage().delete(p.doc_key)
    await db.delete(p)
    await db.commit()


# ---------- «Найти дешевле» ----------

_STOP = {
    "для",
    "под",
    "без",
    "или",
    "и",
    "в",
    "на",
    "с",
    "со",
    "из",
    "по",
    "шт",
    "уп",
    "упак",
    "упаковка",
    "мм",
    "см",
    "м",
    "м2",
    "м²",
    "кг",
    "л",
    "цвет",
    "серия",
    "артикул",
}


def _tokens(title: str) -> list[str]:
    words = re.findall(r"[a-zа-я0-9]+(?:[.,×x][0-9]+)*", _norm(title))
    out: list[str] = []
    for w in words:
        w = w.replace(",", ".")
        if w in _STOP or (len(w) < 3 and not w[0].isdigit()):
            continue
        if w not in out:
            out.append(w)
    return out[:12]


def _score(query: list[str], title: str) -> float:
    if not query:
        return 0.0
    have = set(_tokens(title))
    hits = 0.0
    for q in query:
        if q in have:
            hits += 1
        elif not q[0].isdigit() and len(q) >= 5 and any(h.startswith(q[:5]) for h in have):
            hits += 0.7  # «ламинат»/«ламината», «белый»/«белая»
    return hits / len(query)


def _unit(u: str | None) -> str:
    u = (u or "").lower().replace("²", "2").replace(".", "").strip()
    return {"кв м": "м2", "квм": "м2", "мп": "м", "пм": "м", "штука": "шт"}.get(u, u)


async def find_offers(
    db: AsyncSession, query: str, *, sku: str | None, unit: str | None, ref_price: int | None
) -> list[OfferOut]:
    base = None
    if sku:
        base = (
            await db.execute(select(DesignMaterial).where(DesignMaterial.sku == sku))
        ).scalar_one_or_none()
    words = _tokens(base.title if base else query)
    if not words:
        return []
    stmt = select(DesignMaterial).where(
        DesignMaterial.is_active.is_(True), DesignMaterial.price_kop > 0
    )
    if base is not None:
        stmt = stmt.where(DesignMaterial.kind == base.kind)
    else:
        # Без артикула сужаем выборку самым длинным словом названия.
        longest = max((w for w in words if not w[0].isdigit()), key=len, default=words[0])
        stmt = stmt.where(DesignMaterial.title.ilike(f"%{longest[:6]}%"))
    rows = (await db.execute(stmt.limit(5000))).scalars().all()
    want_unit = _unit(unit or (base.unit if base else None))
    found: list[tuple[int, DesignMaterial]] = []
    for m in rows:
        if want_unit and _unit(m.unit) != want_unit:
            continue
        if (base is not None and m.id == base.id) or _score(words, m.title) >= 0.6:
            found.append((m.price_kop, m))
    found.sort(key=lambda x: (not x[1].in_stock, x[0]))
    return [
        OfferOut(
            title=m.title,
            store=m.store_title or ("Каталог платформы" if m.source == "platform" else m.source),
            price_kop=m.price_kop,
            unit=m.unit,
            url=m.url,
            image_url=m.image_url,
            in_stock=m.in_stock,
            cheaper_by_kop=max(0, (ref_price or 0) - m.price_kop),
        )
        for _, m in found[:10]
    ]


@router.get(
    "/objects/{object_id}/price-search",
    response_model=PriceSearchOut,
    summary="Найти дешевле: цены товара в подключённых магазинах и ссылки на поиск",
)
async def price_search(
    object_id: uuid.UUID,
    current: Auth,
    db: DbSession,
    item_id: uuid.UUID | None = None,
    q: str | None = None,
) -> PriceSearchOut:
    await load_object(db, current, object_id)
    cfg = await cfg_mod.load(db)
    if not cfg.search_enabled:
        raise Problem(409, "feature-off", "Функция «Найти дешевле» выключена администратором")
    sku, unit, ref = None, None, None
    if item_id is not None:
        line = await db.get(EstimateItem, item_id)
        est = await db.get(Estimate, line.estimate_id) if line else None
        if line is None or est is None or est.object_id != object_id:
            raise Problem(404, "not-found", "Строка сметы не найдена")
        query, sku, unit, ref = line.title, line.sku_id, line.unit, line.unit_price_kop
    else:
        query = (q or "").strip()[:200]
    if len(query) < 2:
        raise Problem(422, "empty-query", "Напишите, что ищем")
    offers = await find_offers(db, query, sku=sku, unit=unit, ref_price=ref)
    return PriceSearchOut(
        query=query,
        unit=unit,
        estimate_price_kop=ref,
        offers=offers,
        links=[
            LinkOut(title=link.title, url=link.url.replace("{q}", quote_plus(query)))
            for link in cfg.links
        ],
    )


# ---------- админка ----------


def _admin(current: CurrentUser) -> None:
    if not current.is_platform_admin:
        raise Problem(403, "forbidden", "Только для администратора")


@router.get(
    "/admin/purchases/settings",
    response_model=cfg_mod.PurchasesConfig,
    summary="Настройки «Купил сам» и «Найти дешевле»",
)
async def get_settings_admin(current: Auth, db: DbSession) -> cfg_mod.PurchasesConfig:
    _admin(current)
    return await cfg_mod.load(db)


@router.put(
    "/admin/purchases/settings",
    response_model=cfg_mod.PurchasesConfig,
    summary="Включить/выключить «Купил сам» и «Найти дешевле», ссылки поиска",
)
async def put_settings_admin(
    body: cfg_mod.PurchasesConfig, current: Auth, request: Request, db: DbSession
) -> cfg_mod.PurchasesConfig:
    _admin(current)
    old = (await cfg_mod.load(db)).model_dump(mode="json")
    await cfg_mod.save(db, body)
    audit(
        db,
        entity_type="site_setting",
        entity_id=None,
        action="purchases.settings",
        actor_id=current.id,
        ip=client_ip(request),
        old=old,
        new=body.model_dump(mode="json"),
    )
    await db.commit()
    return body
