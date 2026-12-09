"""Умный дизайн-проект: стиль → план БТИ и комнаты → отделка из каталога → оценка стоимости →
картинки комнат и ролик.

Заказчик (а также администратор и сметчик платформы) создаёт и правит проект; бригада объекта
видит его. Каталог отделки ведут администратор и менеджер закупок.
"""

import asyncio
import json
import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, File, Form, Request, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select, update

from app.core.access import ObjectAccess, load_object
from app.core.audit import audit
from app.core.config import get_settings
from app.core.deps import Auth, CurrentUser, DbSession, PlatformAdmin, client_ip
from app.core.ids import uuid7
from app.core.problems import Problem
from app.core.security import utcnow
from app.core.storage import get_storage, signed_file_url
from app.domain import modules
from app.domain.design import (
    DOOR_KIT,
    DOOR_SIDES,
    DOOR_WIDTHS,
    ROOM_SLOTS,
    ROOM_TYPES,
    SECURITY_KEYS,
    SLOTS,
    STYLE_KEYS,
    STYLES,
)
from app.models import (
    DesignMaterial,
    DesignProject,
    DesignRender,
    DesignVideo,
    Organization,
    StoreFeed,
)
from app.models.enums import OrgRole
from app.modules.ai import privacy
from app.modules.ai import settings as ai_settings
from app.modules.catalog.pricelists import org_name
from app.modules.design import handoff as flow
from app.modules.design import integrations as ext
from app.modules.design import packs, pick_settings, quota, service
from app.modules.design.service import Estimate, Room, SecurityOffer
from app.modules.factory import client as factory
from app.modules.factory import settings as factory_settings
from app.modules.field.antifraud import NotAnImage, inspect_image

router = APIRouter(tags=["design"])

MAX_PLAN_BYTES = 10 * 1024 * 1024


def _can_edit(access: ObjectAccess) -> bool:
    return (
        access.is_customer or access.is_admin or access.is_platform_estimator or access.is_designer
    )


def _check_open(p: DesignProject, access: ObjectAccess, final_ok: bool = False) -> None:
    """В «Ремонте с душой» утверждённый дизайн меняется только через доработку у дизайнера.
    В остальных — заказчик сам нажал «Утвердить дизайн»: картинку и отделку больше не меняем,
    пока он не нажмёт «Вернуть на доработку». Бригаду, смету, ролик можно и после утверждения
    (final_ok)."""
    if p.finalized_at is None:
        return
    if access.obj.soul:
        raise Problem(
            409,
            "design-final",
            "Дизайн утверждён",
            "Чтобы что-то поменять, попросите дизайнера доработать проект.",
        )
    if not final_ok:
        raise Problem(
            409,
            "design-final",
            "Дизайн утверждён",
            "Чтобы что-то поменять, нажмите «Вернуть на доработку» на странице дизайна.",
        )


# ---------- справочники ----------


class StyleOut(BaseModel):
    key: str
    title: str
    about: str
    palette: list[str]


class MaterialOut(BaseModel):
    id: uuid.UUID
    sku: str
    kind: str
    title: str
    brand: str | None
    styles: list[str]
    color: str
    pattern: str
    unit: str
    price_kop: int
    rate: float
    pack_size: float
    pack_title: str | None
    is_active: bool
    source: str = "platform"
    store_title: str | None = None
    url: str | None = None
    image_url: str | None = None
    in_stock: bool = True
    price_updated_at: datetime | None = None
    # Карточка товара.
    vendor_code: str | None = None
    description: str | None = None
    specs: dict[str, str] = {}
    images: list[str] = []
    # Для дверей: ширины полотна, см (пусто — не указаны) и что уже в комплекте.
    door_widths: list[int] = []
    kit_included: list[str] = []


class DesignInfo(BaseModel):
    styles: list[StyleOut]
    room_types: dict[str, str]
    slots: dict[str, str]
    room_slots: dict[str, dict[str, list[str]]]
    plan_reader: bool
    renderer: bool
    video: bool
    stores: list[str] = []
    door_widths: list[int] = DOOR_WIDTHS
    door_sides: dict[str, str] = DOOR_SIDES
    # Из чего состоит дверь «под ключ»: коробка, наличники, фурнитура, доборы.
    door_kit: dict[str, str] = {k: title for k, title, *_ in DOOR_KIT}
    # Что из подбора включено в админке → «Функции».
    pick: dict[str, bool] = pick_settings.DEFAULTS
    # Дополнительные ракурсы комнаты по желанию клиента (админка → «Нейросети»).
    extra_views: bool = False
    views: dict[str, str] = privacy.VIEWS


@router.get("/design/info", response_model=DesignInfo, summary="Стили, комнаты и что подключено")
async def info(current: Auth, db: DbSession) -> DesignInfo:
    ai = await ai_settings.load(db)
    stores = (
        await db.execute(
            select(StoreFeed.title).where(StoreFeed.is_active.is_(True)).order_by(StoreFeed.title)
        )
    ).scalars()
    return DesignInfo(
        stores=list(stores),
        styles=[StyleOut(**s) for s in STYLES],
        room_types=ROOM_TYPES,
        slots=SLOTS,
        room_slots=ROOM_SLOTS,
        plan_reader=ext.plan_reader_enabled(),
        renderer=bool(ai_settings.image_chain(ai)),
        video=await factory_settings.load(db) is not None,
        pick=await pick_settings.load(db),
        extra_views=ai.extra_views,
    )


def _mat_out(m: DesignMaterial) -> MaterialOut:
    out = MaterialOut.model_validate(m, from_attributes=True)
    if m.kind == "door":
        out.door_widths = service.door_widths(m)
        out.kit_included = service.door_kit_included(m)
    return out


@router.get("/design/materials", response_model=list[MaterialOut], summary="Каталог отделки")
async def materials(
    current: Auth, db: DbSession, kind: str | None = None, all: bool = False
) -> list[MaterialOut]:
    stmt = select(DesignMaterial).order_by(DesignMaterial.kind, DesignMaterial.price_kop)
    if kind:
        stmt = stmt.where(DesignMaterial.kind == kind)
    if not (all and _catalog_editor(current)):
        stmt = stmt.where(DesignMaterial.is_active.is_(True))
    return [_mat_out(m) for m in (await db.execute(stmt)).scalars()]


def _catalog_editor(current: CurrentUser) -> bool:
    return current.has_platform_role(OrgRole.platform_admin, OrgRole.procurement_manager)


class MaterialIn(BaseModel):
    sku: str = Field(min_length=2, max_length=100)
    kind: str
    title: str = Field(min_length=2, max_length=300)
    brand: str | None = Field(default=None, max_length=100)
    styles: list[str] = Field(default_factory=list)
    color: str = Field(default="#CCCCCC", pattern=r"^#[0-9A-Fa-f]{6}$")
    pattern: str = Field(default="none", max_length=20)
    unit: str = Field(min_length=1, max_length=10)
    price_kop: int = Field(gt=0, le=10**10)
    rate: float = Field(default=1.0, gt=0, le=100)
    pack_size: float = Field(default=1.0, gt=0, le=1000)
    pack_title: str | None = Field(default=None, max_length=50)
    is_active: bool = True
    url: str | None = Field(default=None, max_length=500, pattern=r"^https://")
    image_url: str | None = Field(default=None, max_length=500, pattern=r"^https://")
    in_stock: bool = True
    # Не переданы — остаются как были (их обычно заполняет фид магазина).
    vendor_code: str | None = Field(default=None, max_length=100)
    description: str | None = Field(default=None, max_length=4000)
    specs: dict[str, str] | None = Field(default=None, max_length=40)
    images: list[str] | None = Field(default=None, max_length=8)


CARD_FIELDS = {"vendor_code", "description", "specs", "images"}


def _check_material(body: MaterialIn) -> None:
    from app.domain.design import KIND_RULES

    if body.kind not in KIND_RULES:
        raise Problem(422, "unknown-kind", "Неизвестный вид материала")
    bad = [s for s in body.styles if s not in STYLE_KEYS]
    if bad:
        raise Problem(422, "unknown-style", f"Неизвестный стиль: {bad[0]}")
    if any(not (u.startswith("https://") and len(u) <= 500) for u in body.images or []):
        raise Problem(422, "bad-image", "Фото — только ссылки https")


@router.post(
    "/design/materials", response_model=MaterialOut, status_code=201, summary="Добавить отделку"
)
async def add_material(
    body: MaterialIn, current: Auth, request: Request, db: DbSession
) -> MaterialOut:
    if not _catalog_editor(current):
        raise Problem(403, "forbidden", "Каталог ведут администратор и менеджер закупок")
    _check_material(body)
    if await db.scalar(select(DesignMaterial.id).where(DesignMaterial.sku == body.sku)):
        raise Problem(409, "sku-exists", "Такой артикул уже есть")
    m = DesignMaterial(id=uuid7(), **body.model_dump(exclude_none=True))
    db.add(m)
    audit(
        db,
        entity_type="design_material",
        entity_id=m.id,
        action="design_material.created",
        actor_id=current.id,
        ip=client_ip(request),
        new={"sku": m.sku, "price_kop": m.price_kop},
    )
    await db.commit()
    return _mat_out(m)


@router.put("/design/materials/{material_id}", response_model=MaterialOut, summary="Изменить")
async def put_material(
    material_id: uuid.UUID, body: MaterialIn, current: Auth, request: Request, db: DbSession
) -> MaterialOut:
    if not _catalog_editor(current):
        raise Problem(403, "forbidden", "Каталог ведут администратор и менеджер закупок")
    _check_material(body)
    m = await db.get(DesignMaterial, material_id)
    if m is None:
        raise Problem(404, "not-found", "Материал не найден")
    old = {"price_kop": m.price_kop, "is_active": m.is_active}
    for k, v in body.model_dump().items():
        if v is None and k in CARD_FIELDS:
            continue
        setattr(m, k, v)
    m.price_updated_at = utcnow()
    audit(
        db,
        entity_type="design_material",
        entity_id=m.id,
        action="design_material.updated",
        actor_id=current.id,
        ip=client_ip(request),
        old=old,
        new={"price_kop": m.price_kop, "is_active": m.is_active},
    )
    await db.commit()
    return _mat_out(m)


# ---------- проект ----------


class RenderOut(BaseModel):
    room_key: str
    view: str = "main"  # ракурс: main — общий вид, остальные — privacy.VIEWS
    status: str
    url: str | None
    error: str | None
    by_photo: bool = False  # нарисована по фото выбранных товаров
    # Картинка нарисована до последних правок дизайна: показываем её с пометкой, а не прячем —
    # картинки платные, и после любой правки они раньше просто исчезали.
    stale: bool = False


class HandoffOut(BaseModel):
    version: int | None
    at: datetime | None
    stale: bool
    estimate_id: uuid.UUID | None
    estimate_status: str | None
    estimate_total_kop: int | None
    order_id: uuid.UUID | None
    order_status: str | None
    order_total_kop: int | None


class DoorOpts(BaseModel):
    width: int
    side: str | None = None
    extension: bool = False
    set: bool = False  # заказчик уже выбрал размер сам


class ProjectOut(BaseModel):
    id: uuid.UUID
    object_id: uuid.UUID
    style: str
    rooms: list[Room]
    selections: dict[str, dict[str, str]]
    pinned: dict[str, list[str]]
    materials: list[MaterialOut]  # всё, что выбрано, — для картинки и подписи
    plan_url: str | None
    plan_type: str | None = None  # application/pdf | image/jpeg | image/png — для превью
    plan_text: str | None
    version: int
    updated_at: datetime
    can_edit: bool
    renders: list[RenderOut]
    video_status: str | None
    video_url: str | None
    soul: bool = False
    finalized_at: datetime | None = None
    # Чей прайс работ: подрядчик объекта (выбран — менять нельзя) или бригада для сравнения.
    pricing_org_id: uuid.UUID | None = None
    pricing_org_name: str | None = None
    pricing_locked: bool = False
    handoff: HandoffOut | None = None
    unavailable: list[str] = []  # «room:slot», где выбранного товара больше нет в продаже
    # Системы безопасности: что выбрано и что можно добавить, с ценой под эту квартиру.
    security: list[str] = []
    security_offer: list[SecurityOffer] = []
    # Что заказчик утвердил: {room_key: [slot]} — только позиции, где товар не меняли.
    approved: dict[str, list[str]] = {}
    # Двери по комнатам: ширина полотна, открывание, доборы.
    door_opts: dict[str, DoorOpts] = {}


async def _project(db: DbSession, object_id: uuid.UUID) -> DesignProject | None:
    return (
        await db.execute(select(DesignProject).where(DesignProject.object_id == object_id))
    ).scalar_one_or_none()


async def _out(
    db: DbSession, p: DesignProject, access: ObjectAccess, current: CurrentUser
) -> ProjectOut:
    await db.refresh(p)  # updated_at ставит база при сохранении
    ids = {mid for sel in p.selections.values() for mid in sel.values()}
    mats = (
        [
            _mat_out(m)
            for m in (
                await db.execute(
                    select(DesignMaterial).where(DesignMaterial.id.in_([uuid.UUID(i) for i in ids]))
                )
            ).scalars()
        ]
        if ids
        else []
    )
    by_id = {str(m.id): m for m in mats}
    pick = await pick_settings.load(db)
    org_id = flow.pricing_org(p, access)
    org = await db.get(Organization, org_id) if org_id else None
    all_renders = (
        await db.execute(
            select(DesignRender)
            .where(DesignRender.project_id == p.id)
            .order_by(DesignRender.created_at)
        )
    ).scalars()
    room_keys = {r["key"] for r in p.rooms}
    # Отдельно по каждому ракурсу комнаты: (комната, ракурс).
    latest: dict[tuple[str, str], DesignRender] = {}
    older: dict[tuple[str, str], DesignRender] = {}
    for r in all_renders:
        if r.room_key not in room_keys:
            continue
        key = (r.room_key, r.view)
        if r.version == p.version:
            latest[key] = r
        elif r.status == "done" and r.storage_key:
            older[key] = r  # последняя готовая из прежних версий
    renders = [(r, False) for k, r in latest.items() if r.status != "failed" or k not in older] + [
        (r, True) for k, r in older.items() if k not in latest or latest[k].status == "failed"
    ]
    return ProjectOut(
        id=p.id,
        object_id=p.object_id,
        style=p.style,
        rooms=[Room(**r) for r in p.rooms],
        selections=p.selections,
        pinned=p.pinned,
        materials=mats,
        plan_url=signed_file_url("plan", p.id, current.id) if p.plan_key else None,
        plan_type=p.plan_type if p.plan_key else None,
        plan_text=p.plan_text,
        version=p.version,
        updated_at=p.updated_at,
        can_edit=_can_edit(access),
        renders=[
            RenderOut(
                room_key=r.room_key,
                view=r.view,
                status=r.status,
                url=signed_file_url("render", r.id, current.id) if r.storage_key else None,
                error=r.error,
                by_photo=r.by_photo,
                stale=stale,
            )
            for r, stale in renders
        ],
        video_status=p.video_status,
        video_url=p.video_url,
        soul=access.obj.soul,
        finalized_at=p.finalized_at,
        pricing_org_id=org.id if org else None,
        pricing_org_name=await org_name(db, org) if org else None,
        pricing_locked=access.obj.contractor_org_id is not None,
        handoff=(
            HandoffOut(**vars(await flow.state(db, p, access)))
            if p.handoff_version is not None
            else None
        ),
        unavailable=[
            f"{room}:{slot}"
            for room, sel in p.selections.items()
            for slot, mid in sel.items()
            if mid in by_id and not by_id[mid].is_active
        ],
        security=p.security or [],
        security_offer=await service.security_offer(db, p, org_id),
        approved=(
            {k: v for k, v in service.approved_slots(p).items() if k in room_keys}
            if pick["approval"]
            else {}
        ),
        door_opts=(
            {
                r["key"]: DoorOpts(**service.door_opts(p, Room(**r)))
                for r in p.rooms
                if "door" in ROOM_SLOTS.get(r["type"], {})
            }
            if pick["door_kit"]
            else {}
        ),
    )


async def _editable(
    db: DbSession, current: CurrentUser, object_id: uuid.UUID, final_ok: bool = False
) -> tuple[DesignProject, ObjectAccess]:
    access = await load_object(db, current, object_id, lock=True)
    if not _can_edit(access):
        raise Problem(403, "forbidden", "Дизайн-проект ведут заказчик и дизайнер")
    modules.require(access.obj, "design")
    p = await _project(db, object_id)
    if p is None:
        raise Problem(404, "not-found", "Сначала выберите стиль")
    _check_open(p, access, final_ok)
    return p, access


def _bump(p: DesignProject) -> None:
    """Любая правка отделки делает прежние картинки и ролик устаревшими."""
    p.version += 1
    p.video_status, p.video_url, p.video_job_id = None, None, None


@router.get(
    "/objects/{object_id}/design", response_model=ProjectOut | None, summary="Дизайн-проект"
)
async def get_project(object_id: uuid.UUID, current: Auth, db: DbSession) -> ProjectOut | None:
    access = await load_object(db, current, object_id)
    p = await _project(db, object_id)
    return await _out(db, p, access, current) if p else None


class StyleIn(BaseModel):
    style: str
    rooms_count: int = Field(default=2, ge=1, le=6)


@router.put("/objects/{object_id}/design", response_model=ProjectOut, summary="Выбрать стиль")
async def put_style(
    object_id: uuid.UUID, body: StyleIn, current: Auth, request: Request, db: DbSession
) -> ProjectOut:
    if body.style not in STYLE_KEYS:
        raise Problem(422, "unknown-style", "Неизвестный стиль")
    access = await load_object(db, current, object_id, lock=True)
    if not _can_edit(access):
        raise Problem(403, "forbidden", "Дизайн-проект ведут заказчик и дизайнер")
    modules.require(access.obj, "design")
    p = await _project(db, object_id)
    if p is not None:
        _check_open(p, access)
    created = p is None
    if p is None:
        rooms = service.suggest_rooms(
            float(access.obj.area_m2) if access.obj.area_m2 else None, body.rooms_count
        )
        p = DesignProject(
            id=uuid7(),
            object_id=object_id,
            style=body.style,
            rooms=[r.model_dump() for r in rooms],
            selections={},
            pinned={},
            created_by=current.id,
        )
        db.add(p)
    old_style = p.style
    p.style = body.style
    rooms = [Room(**r) for r in p.rooms]
    p.selections = service.auto_select(p, rooms, await service.active_materials(db))
    _bump(p)
    await db.flush()
    audit(
        db,
        entity_type="design_project",
        entity_id=p.id,
        action="design.created" if created else "design.style_changed",
        actor_id=current.id,
        ip=client_ip(request),
        old=None if created else {"style": old_style},
        new={"style": body.style},
    )
    await db.commit()
    return await _out(db, p, access, current)


@router.post(
    "/objects/{object_id}/design/plan", response_model=ProjectOut, summary="Загрузить план БТИ"
)
async def upload_plan(
    object_id: uuid.UUID,
    current: Auth,
    request: Request,
    db: DbSession,
    plan: UploadFile = File(...),
    replace_rooms: bool = Form(default=True),
) -> ProjectOut:
    p, access = await _editable(db, current, object_id)
    data = await plan.read(MAX_PLAN_BYTES + 1)
    if len(data) > MAX_PLAN_BYTES:
        raise Problem(413, "file-too-large", "План больше 10 МБ")
    if data[:5] == b"%PDF-":
        content_type, ext_ = "application/pdf", "pdf"
    else:
        try:
            info = await asyncio.to_thread(inspect_image, data)
        except NotAnImage:
            # План часто сканируют в PNG — inspect_image принимает только фото.
            if data[:8] == b"\x89PNG\r\n\x1a\n":
                content_type, ext_ = "image/png", "png"
            else:
                raise Problem(422, "bad-plan", "Нужен план в PDF, JPEG или PNG") from None
        else:
            content_type, ext_ = info.content_type, info.ext
    key = f"plans/{object_id}/{uuid7()}.{ext_}"
    await get_storage().put(key, data, content_type)
    p.plan_key, p.plan_type = key, content_type
    found: list[Room] = []
    if ext.plan_reader_enabled():
        try:
            p.plan_text = (await ext.read_plan(data, content_type))[:20000]
            found = service.parse_explication(p.plan_text)
        except Exception as exc:  # noqa: BLE001 — сбой распознавания не мешает загрузке плана
            p.plan_text = None
            import logging

            logging.getLogger(__name__).warning("План не распознан: %s", exc)
    if found and replace_rooms:
        p.rooms = [r.model_dump() for r in found]
        p.pinned = {}
        p.selections = service.auto_select(p, found, await service.active_materials(db))
        _bump(p)
    audit(
        db,
        entity_type="design_project",
        entity_id=p.id,
        action="design.plan_uploaded",
        actor_id=current.id,
        ip=client_ip(request),
        new={"rooms_found": len(found)},
    )
    await db.commit()
    return await _out(db, p, access, current)


class RoomsIn(BaseModel):
    rooms: list[Room] = Field(min_length=1, max_length=20)


@router.put("/objects/{object_id}/design/rooms", response_model=ProjectOut, summary="Комнаты")
async def put_rooms(
    object_id: uuid.UUID, body: RoomsIn, current: Auth, request: Request, db: DbSession
) -> ProjectOut:
    p, access = await _editable(db, current, object_id)
    keys = [r.key for r in body.rooms]
    if len(set(keys)) != len(keys):
        raise Problem(422, "duplicate-room", "У комнат повторяются ключи")
    # Комната сменила тип — её выбор отделки уже не подходит.
    old_types = {r["key"]: r["type"] for r in p.rooms}
    pinned = {
        k: v
        for k, v in p.pinned.items()
        if k in keys and old_types.get(k) == next(r.type for r in body.rooms if r.key == k)
    }
    selections = {k: v for k, v in p.selections.items() if k in pinned}
    p.rooms = [r.model_dump() for r in body.rooms]
    p.pinned = pinned
    p.selections = selections
    p.selections = service.auto_select(p, body.rooms, await service.active_materials(db))
    _bump(p)
    audit(
        db,
        entity_type="design_project",
        entity_id=p.id,
        action="design.rooms_updated",
        actor_id=current.id,
        ip=client_ip(request),
        new={"rooms": len(body.rooms)},
    )
    await db.commit()
    return await _out(db, p, access, current)


class ChoiceIn(BaseModel):
    material_id: uuid.UUID | None = None  # None — вернуть подбор по стилю
    approve: bool = False  # выбрал в карточке — сразу утвердил


@router.put(
    "/objects/{object_id}/design/rooms/{room_key}/{slot}",
    response_model=ProjectOut,
    summary="Поменять отделку в комнате",
)
async def choose(
    object_id: uuid.UUID,
    room_key: str,
    slot: str,
    body: ChoiceIn,
    current: Auth,
    request: Request,
    db: DbSession,
) -> ProjectOut:
    p, access = await _editable(db, current, object_id)
    room = next((Room(**r) for r in p.rooms if r["key"] == room_key), None)
    if room is None:
        raise Problem(404, "not-found", "Комнаты нет в проекте")
    if slot not in ROOM_SLOTS[room.type]:
        raise Problem(422, "bad-slot", "В этой комнате такого нет")
    selections = {k: dict(v) for k, v in p.selections.items()}
    pinned = {k: list(v) for k, v in p.pinned.items()}
    if body.material_id is None:
        pinned[room_key] = [s for s in pinned.get(room_key, []) if s != slot]
        m = service.pick(await service.active_materials(db), room.type, slot, p.style)
        if m:
            selections.setdefault(room_key, {})[slot] = str(m.id)
    else:
        m = await db.get(DesignMaterial, body.material_id)
        if m is None or not m.is_active:
            raise Problem(404, "not-found", "Материала нет в каталоге")
        if m.kind not in ROOM_SLOTS[room.type][slot]:
            raise Problem(422, "wrong-kind", "Этот материал сюда не подходит")
        selections.setdefault(room_key, {})[slot] = str(m.id)
        pinned[room_key] = sorted({*pinned.get(room_key, []), slot})
        if body.approve and (await pick_settings.load(db))["approval"]:
            approved = {k: dict(v) for k, v in (p.approved or {}).items()}
            approved.setdefault(room_key, {})[slot] = str(m.id)
            p.approved = approved
    p.selections, p.pinned = selections, pinned
    _bump(p)
    audit(
        db,
        entity_type="design_project",
        entity_id=p.id,
        action="design.choice",
        actor_id=current.id,
        ip=client_ip(request),
        new={"room": room_key, "slot": slot, "material_id": body.material_id},
    )
    await db.commit()
    return await _out(db, p, access, current)


class ApproveIn(BaseModel):
    """Без комнаты — вся отделка; без позиции — вся комната."""

    room_key: str | None = Field(default=None, max_length=20)
    slot: str | None = Field(default=None, max_length=20)
    approved: bool = True


@router.put(
    "/objects/{object_id}/design/approve",
    response_model=ProjectOut,
    summary="Утвердить отделку (позицию, комнату или всё)",
)
async def approve(
    object_id: uuid.UUID, body: ApproveIn, current: Auth, request: Request, db: DbSession
) -> ProjectOut:
    p, access = await _editable(db, current, object_id, final_ok=True)
    await pick_settings.require(db, "approval")
    if body.slot and not body.room_key:
        raise Problem(422, "bad-slot", "Укажите комнату")
    keys = {r["key"] for r in p.rooms}
    if body.room_key and body.room_key not in keys:
        raise Problem(404, "not-found", "Комнаты нет в проекте")
    approved = {k: dict(v) for k, v in (p.approved or {}).items() if k in keys}
    changed = 0
    for room_key, sel in p.selections.items():
        if room_key not in keys or (body.room_key and room_key != body.room_key):
            continue
        for slot, mid in sel.items():
            if body.slot and slot != body.slot:
                continue
            if body.approved:
                if approved.get(room_key, {}).get(slot) != mid:
                    approved.setdefault(room_key, {})[slot] = mid
                    changed += 1
            elif slot in approved.get(room_key, {}):
                del approved[room_key][slot]
                changed += 1
    if body.slot and body.room_key and body.slot not in p.selections.get(body.room_key, {}):
        raise Problem(422, "bad-slot", "В этой комнате такого нет")
    p.approved = {k: v for k, v in approved.items() if v}
    if changed:
        audit(
            db,
            entity_type="design_project",
            entity_id=p.id,
            action="design.approve" if body.approved else "design.unapprove",
            actor_id=current.id,
            ip=client_ip(request),
            new={"room": body.room_key, "slot": body.slot, "count": changed},
        )
    await db.commit()
    return await _out(db, p, access, current)


class DoorIn(BaseModel):
    width: int
    side: str | None = None  # left | right | None — уточнит замерщик
    extension: bool = False  # доборы: стена толще коробки


@router.put(
    "/objects/{object_id}/design/doors/{room_key}",
    response_model=ProjectOut,
    summary="Дверь в комнате: ширина полотна, открывание, доборы",
)
async def put_door(
    object_id: uuid.UUID,
    room_key: str,
    body: DoorIn,
    current: Auth,
    request: Request,
    db: DbSession,
) -> ProjectOut:
    p, access = await _editable(db, current, object_id, final_ok=True)
    await pick_settings.require(db, "door_kit")
    room = next((Room(**r) for r in p.rooms if r["key"] == room_key), None)
    if room is None:
        raise Problem(404, "not-found", "Комнаты нет в проекте")
    if "door" not in ROOM_SLOTS[room.type]:
        raise Problem(422, "bad-slot", "В этой комнате нет двери")
    if body.width not in DOOR_WIDTHS:
        raise Problem(422, "bad-width", "Такой ширины полотна нет: 60, 70, 80 или 90 см")
    if body.side is not None and body.side not in DOOR_SIDES:
        raise Problem(422, "bad-side", "Открывание: левое или правое")
    opts = {"width": body.width, "side": body.side, "extension": body.extension}
    if (p.door_opts or {}).get(room_key) == opts:
        return await _out(db, p, access, current)
    p.door_opts = {**(p.door_opts or {}), room_key: opts}
    # Дверь стала другой — прежнее утверждение двери снимаем.
    approved = {k: dict(v) for k, v in (p.approved or {}).items()}
    if approved.get(room_key, {}).pop("door", None) is not None:
        p.approved = {k: v for k, v in approved.items() if v}
    await _bump_keep_renders(db, p)
    audit(
        db,
        entity_type="design_project",
        entity_id=p.id,
        action="design.door",
        actor_id=current.id,
        ip=client_ip(request),
        new={"room": room_key, **opts},
    )
    await db.commit()
    return await _out(db, p, access, current)


async def _bump_keep_renders(db: DbSession, p: DesignProject) -> None:
    """Смета меняется — новая версия, чтобы сайт предложил пересобрать смету и корзину.
    Отделка на картинке та же, поэтому картинки и ролик остаются актуальными."""
    old = p.version
    p.version += 1
    await db.execute(
        update(DesignRender)
        .where(DesignRender.project_id == p.id, DesignRender.version == old)
        .values(version=p.version)
    )


class PickSwitchIn(BaseModel):
    approval: bool | None = None
    door_kit: bool | None = None


@router.get(
    "/admin/design/pick", response_model=dict[str, bool], summary="Выключатели подбора отделки"
)
async def get_pick(current: PlatformAdmin, db: DbSession) -> dict[str, bool]:
    return await pick_settings.load(db)


@router.put("/admin/design/pick", response_model=dict[str, bool], summary="Включить или выключить")
async def put_pick(
    body: PickSwitchIn, current: PlatformAdmin, request: Request, db: DbSession
) -> dict[str, bool]:
    old = await pick_settings.load(db)
    new = await pick_settings.save(db, body.model_dump(exclude_none=True))
    audit(
        db,
        entity_type="site_setting",
        entity_id=None,
        action="design_pick_changed",
        actor_id=current.user.id,
        ip=client_ip(request),
        old=old,
        new=new,
    )
    await db.commit()
    return new


class SecurityIn(BaseModel):
    systems: list[str] = Field(default_factory=list, max_length=len(SECURITY_KEYS))


@router.put(
    "/objects/{object_id}/design/security",
    response_model=ProjectOut,
    summary="Системы безопасности в ремонте",
)
async def put_security(
    object_id: uuid.UUID, body: SecurityIn, current: Auth, request: Request, db: DbSession
) -> ProjectOut:
    p, access = await _editable(db, current, object_id, final_ok=True)
    unknown = set(body.systems) - set(SECURITY_KEYS)
    if unknown:
        raise Problem(422, "bad-security", "Такой системы безопасности нет")
    chosen = [k for k in SECURITY_KEYS if k in body.systems]
    if chosen == (p.security or []):
        return await _out(db, p, access, current)
    p.security = chosen
    await _bump_keep_renders(db, p)
    audit(
        db,
        entity_type="design_project",
        entity_id=p.id,
        action="design.security",
        actor_id=current.id,
        ip=client_ip(request),
        new={"systems": chosen},
    )
    await db.commit()
    return await _out(db, p, access, current)


@router.get(
    "/objects/{object_id}/design/estimate", response_model=Estimate, summary="Оценка стоимости"
)
async def get_estimate(
    object_id: uuid.UUID, current: Auth, db: DbSession, org_id: uuid.UUID | None = None
) -> Estimate:
    """Оценка по дизайну. org_id — посчитать работы по прайсу другой бригады (для сравнения)."""
    access = await load_object(db, current, object_id)
    p = await _project(db, object_id)
    if p is None:
        raise Problem(404, "not-found", "Дизайн-проекта нет")
    if org_id is not None and org_id not in {b.id for b in await flow.priced_brigades(db)}:
        raise Problem(404, "not-found", "У этой бригады нет прайса на платформе")
    return await service.estimate(db, p, org_id or flow.pricing_org(p, access))


# ---------- картинки и ролик ----------


class RendersIn(BaseModel):
    # Картинки платные: по умолчанию рисуем одну комнату. Без room_key — все сразу.
    room_key: str | None = Field(default=None, max_length=40)
    # Ракурс. Кроме общего вида — только для одной комнаты и после её общего вида.
    view: Literal["main", "window", "door", "corner", "detail"] = "main"


@router.post(
    "/objects/{object_id}/design/renders",
    response_model=ProjectOut,
    summary="Нарисовать комнату (или все) нейросетью",
)
async def order_renders(
    object_id: uuid.UUID,
    current: Auth,
    request: Request,
    db: DbSession,
    body: RendersIn | None = None,
) -> ProjectOut:
    p, access = await _editable(db, current, object_id)
    only = body.room_key if body else None
    if only is not None and only not in {r["key"] for r in p.rooms}:
        raise Problem(404, "room-not-found", "Такого помещения нет в проекте")
    ai_cfg = await ai_settings.load(db)
    if not ai_settings.image_chain(ai_cfg):
        raise Problem(409, "renderer-off", "Нейросеть для картинок не подключена")
    view = body.view if body else "main"
    if view != "main":
        if not ai_cfg.extra_views:
            raise Problem(409, "views-off", "Дополнительные ракурсы выключены")
        if only is None:
            raise Problem(422, "room-required", "Ракурс рисуется для одной комнаты")
    rows = list(
        (
            await db.execute(
                select(DesignRender).where(
                    DesignRender.project_id == p.id,
                    DesignRender.version == p.version,
                    DesignRender.status != "failed",
                )
            )
        ).scalars()
    )
    # Общий вид комнаты — образец, чтобы другие ракурсы показывали ту же комнату.
    main = next(
        (
            r
            for r in rows
            if r.room_key == only and r.view == "main" and r.status == "done" and r.storage_key
        ),
        None,
    )
    if view != "main" and main is None:
        raise Problem(409, "main-view-first", "Сначала нарисуйте общий вид этой комнаты")
    existing = {r.room_key for r in rows if r.view == view}
    todo = [
        Room(**r)
        for r in p.rooms
        if r["key"] not in existing and (only is None or r["key"] == only)
    ]
    # Лимиты тарифа (админка → «Дизайн и контент»). Администратор может дорисовать сверх них.
    if not access.is_admin:
        await quota.check_renders(db, access.obj, p, len(todo))
    mats = {str(m.id): m for m in await service.active_materials(db)}
    # Правки клиента к этому варианту (раунды через Миру) рисуются и в новых картинках.
    wishes = await packs.wishes(db, p)
    # Фото выбранных товаров как образец для нейросети (админка → «Нейросети»).
    refs_mode = ai_cfg.photo_refs
    approved = service.approved_slots(p)
    for room in todo:
        brief = service.room_brief(p, room, mats)
        ref_slots = (
            None
            if refs_mode == "off"
            else set(approved.get(room.key, []))
            if refs_mode == "approved"
            else set(brief["finishes"])
        )
        db.add(
            DesignRender(
                id=uuid7(),
                project_id=p.id,
                room_key=room.key,
                version=p.version,
                style=p.style,
                status="queued",
                # Обезличенное описание комнаты; текст запроса собирается под сервис.
                view=view,
                prompt=json.dumps(
                    packs.add_wishes(_render_brief(p.style, brief, ref_slots, view, main), wishes),
                    ensure_ascii=False,
                ),
            )
        )
    audit(
        db,
        entity_type="design_project",
        entity_id=p.id,
        action="design.renders_ordered",
        actor_id=current.id,
        ip=client_ip(request),
    )
    await db.commit()
    return await _out(db, p, access, current)


def _render_brief(
    style: str,
    brief: dict,
    ref_slots: set[str] | None,
    view: str,
    main: DesignRender | None,
) -> dict:
    out = privacy.brief_for_ai(style, brief, ref_slots, view)
    if view != "main" and main is not None and main.storage_key:
        # Где лежит общий вид — его читает наш сервер, наружу уходит только сама картинка.
        out["base_key"] = main.storage_key
    return out


# Ссылки на картинки комнат для завода живут 12 часов: ролик может ждать в очереди.
VIDEO_IMAGE_TTL_S = 12 * 3600


async def _video_brief(
    db: DbSession, p: DesignProject, mats: dict, est: Estimate, current: CurrentUser
) -> dict:
    """Обезличенный бриф ролика: стиль, типы и площади комнат, отделка, примерная сумма
    и готовые картинки комнат (по подписанным ссылкам). Названия комнат, имена, адрес и
    телефоны не уходят."""
    rooms = [Room(**r) for r in p.rooms]
    briefs = [privacy.brief_for_ai(p.style, service.room_brief(p, r, mats)) for r in rooms]
    renders = {
        r.room_key: r
        for r in (
            await db.execute(
                select(DesignRender).where(
                    DesignRender.project_id == p.id,
                    DesignRender.version == p.version,
                    DesignRender.status == "done",
                    DesignRender.storage_key.is_not(None),
                    DesignRender.view == "main",
                )
            )
        ).scalars()
    }
    base = get_settings().public_base_url.rstrip("/")
    images = []
    # Картинки в порядке комнат, не больше четырёх: из них завод делает сцены ролика.
    for room, b in zip(rooms, briefs, strict=True):
        render = renders.get(room.key)
        if render is None or len(images) == 4:
            continue
        url = base + signed_file_url("render", render.id, current.id, ttl_s=VIDEO_IMAGE_TTL_S)
        if url.startswith("https://"):
            images.append({"url": url, "room_type": b["room_type"]})
    return {
        "kind": "design",
        "project_id": str(p.id),
        "version": p.version,
        "style": p.style,
        "rooms": briefs,
        "images": images,
        "total_rub": est.total_kop // 100,
        "lang": "ru",
        "brand": await factory_settings.brand(db, small=True),
    }


@router.post(
    "/objects/{object_id}/design/video", response_model=ProjectOut, summary="Заказать ролик"
)
async def order_video(
    object_id: uuid.UUID, current: Auth, request: Request, db: DbSession
) -> ProjectOut:
    p, access = await _editable(db, current, object_id, final_ok=True)
    conn = await factory_settings.load(db)
    if conn is None:
        raise Problem(409, "video-off", "Ролики подключим, когда будет готов контент-завод")
    if not access.is_admin:
        await quota.check_video(db, access.obj, p)
    mats = {str(m.id): m for m in await service.active_materials(db)}
    est = await service.estimate(db, p)
    p.video_job_id = None
    try:
        p.video_job_id = await factory.order(conn, await _video_brief(db, p, mats, est, current))
    except Exception:  # noqa: BLE001
        raise Problem(502, "video-failed", "Контент-завод не ответил, попробуйте позже") from None
    p.video_status, p.video_url, p.video_requested_at = "processing", None, utcnow()
    # История роликов: для лимита по тарифу и чтобы прежние ролики не терялись после правок.
    db.add(
        DesignVideo(
            id=uuid7(),
            project_id=p.id,
            version=p.version,
            style=p.style,
            job_id=p.video_job_id,
            status="processing",
        )
    )
    audit(
        db,
        entity_type="design_project",
        entity_id=p.id,
        action="design.video_ordered",
        actor_id=current.id,
        ip=client_ip(request),
    )
    await db.commit()
    return await _out(db, p, access, current)


# ---------- бригады, смета и корзина из дизайна ----------


class BrigadeOut(BaseModel):
    org_id: uuid.UUID
    name: str
    rating: float | None
    works_kop: int
    total_kop: int
    covered: int
    works_total: int
    chosen: bool


@router.get(
    "/objects/{object_id}/design/brigades",
    response_model=list[BrigadeOut],
    summary="Сравнить бригады: сколько стоят работы по их прайсам",
)
async def brigades(object_id: uuid.UUID, current: Auth, db: DbSession) -> list[BrigadeOut]:
    access = await load_object(db, current, object_id)
    p = await _project(db, object_id)
    if p is None:
        raise Problem(404, "not-found", "Дизайн-проекта нет")
    chosen = flow.pricing_org(p, access)
    return [BrigadeOut(**vars(b), chosen=b.org_id == chosen) for b in await flow.compare(db, p)]


class PricingIn(BaseModel):
    org_id: uuid.UUID | None = None


@router.put(
    "/objects/{object_id}/design/pricing",
    response_model=ProjectOut,
    summary="Считать работы по прайсу бригады",
)
async def put_pricing(
    object_id: uuid.UUID, body: PricingIn, current: Auth, request: Request, db: DbSession
) -> ProjectOut:
    p, access = await _editable(db, current, object_id, final_ok=True)
    if access.obj.contractor_org_id is not None:
        raise Problem(
            409,
            "contractor-chosen",
            "Подрядчик объекта уже выбран",
            "Работы считаются по его прайсу.",
        )
    if body.org_id is not None and body.org_id not in {
        b.id for b in await flow.priced_brigades(db)
    }:
        raise Problem(404, "not-found", "У этой бригады нет прайса на платформе")
    p.pricing_org_id = body.org_id
    audit(
        db,
        entity_type="design_project",
        entity_id=p.id,
        action="design.pricing",
        actor_id=current.id,
        ip=client_ip(request),
        new={"org_id": body.org_id},
    )
    await db.commit()
    return await _out(db, p, access, current)


class HandoffIn(BaseModel):
    estimate: bool = True
    materials: bool = True


class HandoffResultOut(BaseModel):
    project: ProjectOut
    estimate_id: uuid.UUID | None
    order_id: uuid.UUID | None
    notes: list[str]


@router.post(
    "/objects/{object_id}/design/handoff",
    response_model=HandoffResultOut,
    summary="Собрать из дизайна смету на утверждение и корзину материалов",
)
async def post_handoff(
    object_id: uuid.UUID, body: HandoffIn, current: Auth, request: Request, db: DbSession
) -> HandoffResultOut:
    p, access = await _editable(db, current, object_id, final_ok=True)
    if not (body.estimate or body.materials):
        raise Problem(422, "validation-error", "Выберите, что собрать: смету или материалы")
    if not p.rooms or not any(p.selections.values()):
        raise Problem(
            409, "design-empty", "В дизайне пока нет отделки", "Выберите стиль и комнаты."
        )
    est = await service.estimate(db, p, flow.pricing_org(p, access))
    gone = [w for w in est.warnings if "больше не продаётся" in w]
    if gone:
        raise Problem(
            409,
            "materials-gone",
            "Часть выбранных товаров больше не продаётся",
            " ".join(gone[:3]),
        )
    res = await flow.handoff(
        db, p, access, current.id, want_estimate=body.estimate, want_order=body.materials
    )
    audit(
        db,
        entity_type="design_project",
        entity_id=p.id,
        action="design.handoff",
        actor_id=current.id,
        ip=client_ip(request),
        new={
            "version": p.version,
            "estimate_id": res.estimate_id,
            "order_id": res.order_id,
            "org_id": p.handoff_org_id,
        },
    )
    await db.commit()
    return HandoffResultOut(
        project=await _out(db, p, access, current),
        estimate_id=res.estimate_id,
        order_id=res.order_id,
        notes=res.notes,
    )
