"""«Заезжай и живи»: комплект квартиры по комнатам, партнёры по категориям, картинки комнат
с мебелью и передача комплекта менеджеру. Подробно — docs/movein.md."""

import uuid
from datetime import datetime

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select

from app.core.access import ObjectAccess, load_object
from app.core.audit import audit
from app.core.deps import Auth, CurrentUser, DbSession, PlatformAdmin, client_ip
from app.core.ids import uuid7
from app.core.problems import Problem
from app.core.storage import signed_file_url
from app.domain import modules as M
from app.domain.lux import ORDER_STATUSES
from app.domain.movein import CATEGORIES, ITEM_STATES, TIERS, partner_link
from app.models import (
    DesignProject,
    FurnitureOrder,
    HomePartner,
    MoveinItem,
    MoveinKit,
    MoveinRender,
)
from app.models.enums import ObjectStatus
from app.modules.ai import settings as ai_settings
from app.modules.design import service as design
from app.modules.lux.router import MANAGER_ROLES
from app.modules.movein import config as C
from app.modules.movein import service
from app.modules.notifications import service as notes

router = APIRouter(tags=["movein"])

URL_RX = r"^https?://"


def _is_manager(current: CurrentUser) -> bool:
    return current.has_platform_role(*MANAGER_ROLES)


def _can_edit(access: ObjectAccess, current: CurrentUser) -> bool:
    return access.is_customer or access.is_admin or _is_manager(current)


# ---------- что видит заказчик ----------


class PartnerOut(BaseModel):
    id: uuid.UUID
    name: str
    categories: list[str]
    perk: str | None
    ad_label: str | None
    site_url: str | None


class ItemOut(BaseModel):
    id: uuid.UUID
    category: str
    title: str
    qty: int
    price_kop: int
    total_kop: int
    partner_id: uuid.UUID | None
    partner: str | None
    ad_label: str | None
    has_link: bool
    image_url: str | None
    source: str
    state: str
    visible: bool


class RenderOut(BaseModel):
    status: str
    url: str | None
    error: str | None


class RoomOut(BaseModel):
    key: str
    name: str
    type: str
    items: list[ItemOut]
    total_kop: int
    render: RenderOut | None


class OrderRef(BaseModel):
    id: uuid.UUID
    number: int
    status: str
    status_title: str


class MoveinOut(BaseModel):
    # Модуль включён на объекте и функция включена в админке.
    enabled: bool
    # Показать предложение «Ремонт принят — заезжайте в готовую квартиру».
    offer: bool
    tier: str | None
    rooms: list[RoomOut]
    total_kop: int
    approved_kop: int
    bought_kop: int
    partners: list[PartnerOut]
    can_edit: bool
    can_manage: bool
    manager_order: bool
    order: OrderRef | None
    renders_left: int | None
    renderer_on: bool
    updated_at: datetime | None


class InfoOut(BaseModel):
    enabled: bool
    offer_in_design: bool
    categories: dict[str, str]
    tiers: dict[str, str]
    tier_factors: dict[str, float]


@router.get("/movein/info", response_model=InfoOut, summary="Справочники «Заезжай и живи»")
async def info(current: Auth, db: DbSession) -> InfoOut:
    cfg = await C.load(db)
    return InfoOut(
        enabled=cfg.enabled,
        offer_in_design=cfg.enabled and cfg.offer_in_design,
        categories=CATEGORIES,
        tiers=TIERS,
        tier_factors=cfg.tier_factors,
    )


def _partner_out(p: HomePartner) -> PartnerOut:
    return PartnerOut(
        id=p.id,
        name=p.name,
        categories=list(p.categories or []),
        perk=p.perk,
        ad_label=p.ad_label,
        site_url=p.site_url,
    )


async def _renders_used(db: DbSession, kit_id: uuid.UUID) -> int:
    return int(
        await db.scalar(
            select(func.count())
            .select_from(MoveinRender)
            .where(MoveinRender.kit_id == kit_id, MoveinRender.status != "failed")
        )
        or 0
    )


async def _out(
    db: DbSession, access: ObjectAccess, current: CurrentUser, cfg: C.MoveinConfig
) -> MoveinOut:
    obj = access.obj
    enabled = cfg.enabled and M.is_on(obj.modules, "movein")
    kit = await db.scalar(select(MoveinKit).where(MoveinKit.object_id == obj.id))
    partners = await service.active_partners(db)
    by_id = {p.id: p for p in partners}
    rooms: list[RoomOut] = []
    total = approved = bought = 0
    order_ref = None
    renders_left = None
    if kit is not None:
        items = list(
            (
                await db.execute(
                    select(MoveinItem)
                    .where(MoveinItem.kit_id == kit.id)
                    .order_by(MoveinItem.sort, MoveinItem.created_at)
                )
            ).scalars()
        )
        # Партнёры могли выключиться — у них же и ссылки берём только у активных.
        all_partners = {
            p.id: p
            for p in (
                await db.execute(
                    select(HomePartner).where(
                        HomePartner.id.in_({i.partner_id for i in items if i.partner_id})
                    )
                )
            ).scalars()
        }
        renders: dict[str, MoveinRender] = {}
        for r in (
            await db.execute(
                select(MoveinRender)
                .where(MoveinRender.kit_id == kit.id)
                .order_by(MoveinRender.created_at)
            )
        ).scalars():
            renders[r.room_key] = r  # последняя картинка комнаты
        grouped: dict[str, list[MoveinItem]] = {}
        for i in items:
            grouped.setdefault(i.room_key, []).append(i)
        # Комнаты — в порядке проекта, затем те, которых в проекте уже нет.
        project_rooms, _ = await service.rooms_of(db, obj)
        order_keys = [str(r["key"]) for r in project_rooms if r["key"] in grouped]
        order_keys += [k for k in grouped if k not in order_keys]
        for key in order_keys:
            its = sorted(grouped[key], key=lambda x: (x.sort, x.created_at))
            outs = []
            room_total = 0
            for i in its:
                p = all_partners.get(i.partner_id) if i.partner_id else None
                active = p is not None and p.id in by_id
                line = i.price_kop * i.qty
                room_total += line
                if i.state == "approved":
                    approved += line
                elif i.state == "bought":
                    bought += line
                outs.append(
                    ItemOut(
                        id=i.id,
                        category=i.category,
                        title=i.title,
                        qty=i.qty,
                        price_kop=i.price_kop,
                        total_kop=line,
                        partner_id=i.partner_id if active else None,
                        partner=p.name if active and p else None,
                        ad_label=p.ad_label if active and p else None,
                        has_link=bool(i.link) and (active or i.partner_id is None),
                        image_url=i.image_url,
                        source=i.source,
                        state=i.state,
                        visible=i.visible,
                    )
                )
            total += room_total
            rr = renders.get(key)
            rooms.append(
                RoomOut(
                    key=key,
                    name=its[0].room_name,
                    type=its[0].room_type,
                    items=outs,
                    total_kop=room_total,
                    render=RenderOut(
                        status=rr.status,
                        url=signed_file_url("movein", rr.id, current.id)
                        if rr.storage_key
                        else None,
                        error=rr.error,
                    )
                    if rr
                    else None,
                )
            )
        if kit.furniture_order_id:
            o = await db.get(FurnitureOrder, kit.furniture_order_id)
            if o is not None:
                order_ref = OrderRef(
                    id=o.id,
                    number=o.number,
                    status=o.status,
                    status_title=ORDER_STATUSES.get(o.status, o.status),
                )
        if not access.is_admin:
            renders_left = max(cfg.renders_per_object - await _renders_used(db, kit.id), 0)
    can_edit = enabled and _can_edit(access, current) and obj.status != ObjectStatus.cancelled
    return MoveinOut(
        enabled=enabled,
        offer=enabled and kit is not None and kit.offered_at is not None and order_ref is None,
        tier=kit.tier if kit else None,
        rooms=rooms,
        total_kop=total,
        approved_kop=approved,
        bought_kop=bought,
        partners=[_partner_out(p) for p in partners] if enabled else [],
        can_edit=can_edit,
        can_manage=access.is_admin or _is_manager(current),
        manager_order=cfg.manager_order,
        order=order_ref,
        renders_left=renders_left,
        renderer_on=bool(ai_settings.image_chain(await ai_settings.load(db))),
        updated_at=kit.updated_at if kit else None,
    )


async def _access(db: DbSession, current: CurrentUser, object_id: uuid.UUID, *, lock: bool = False):  # type: ignore[no-untyped-def]
    access = await load_object(db, current, object_id, lock=lock)
    # Подборка — личное дело заказчика: бригаде и инженерам она не нужна.
    if not (access.is_customer or access.is_admin or _is_manager(current)):
        raise Problem(403, "forbidden", "Подборку видит заказчик и менеджер платформы")
    return access


async def _editable(db: DbSession, current: CurrentUser, object_id: uuid.UUID):  # type: ignore[no-untyped-def]
    access = await _access(db, current, object_id, lock=True)
    cfg = await C.load(db)
    if not cfg.enabled:
        raise Problem(409, "movein-off", "«Заезжай и живи» сейчас выключено")
    M.require(access.obj, "movein")
    if access.obj.status == ObjectStatus.cancelled:
        raise Problem(409, "object-closed", "Объект закрыт")
    return access, cfg


@router.get("/objects/{object_id}/movein", response_model=MoveinOut, summary="Комплект квартиры")
async def get_kit(object_id: uuid.UUID, current: Auth, db: DbSession) -> MoveinOut:
    access = await _access(db, current, object_id)
    return await _out(db, access, current, await C.load(db))


class BuildIn(BaseModel):
    tier: str = Field(default="comfort")

    @field_validator("tier")
    @classmethod
    def _tier(cls, v: str) -> str:
        if v not in TIERS:
            raise ValueError("Уровень: base, comfort или premium")
        return v


@router.post(
    "/objects/{object_id}/movein",
    response_model=MoveinOut,
    summary="Собрать комплект (или пересобрать на другом уровне)",
)
async def build_kit(
    object_id: uuid.UUID, body: BuildIn, current: Auth, request: Request, db: DbSession
) -> MoveinOut:
    access, cfg = await _editable(db, current, object_id)
    kit, created = await service.get_or_create_kit(db, access.obj, cfg, current.id, body.tier)
    if not created:
        await service.build(db, kit, access.obj, cfg, body.tier)
        kit.updated_at = func.now()
    audit(
        db,
        entity_type="object",
        entity_id=access.obj.id,
        action="movein.built",
        actor_id=current.id,
        ip=client_ip(request),
        new={"tier": body.tier},
    )
    await db.commit()
    return await _out(db, access, current, cfg)


class ItemIn(BaseModel):
    room_key: str = Field(min_length=1, max_length=20)
    category: str
    title: str = Field(min_length=2, max_length=300)
    qty: int = Field(default=1, ge=1, le=100)
    price_kop: int = Field(default=0, ge=0, le=10**11)
    partner_id: uuid.UUID | None = None
    link: str | None = Field(default=None, max_length=1000, pattern=URL_RX)

    @field_validator("category")
    @classmethod
    def _cat(cls, v: str) -> str:
        if v not in CATEGORIES:
            raise ValueError("Неизвестная категория")
        return v


async def _kit(db: DbSession, object_id: uuid.UUID) -> MoveinKit:
    kit = await db.scalar(select(MoveinKit).where(MoveinKit.object_id == object_id))
    if kit is None:
        raise Problem(404, "no-kit", "Комплект ещё не собран")
    return kit


async def _partner(db: DbSession, partner_id: uuid.UUID | None) -> HomePartner | None:
    if partner_id is None:
        return None
    p = await db.get(HomePartner, partner_id)
    if p is None or not p.is_active:
        raise Problem(404, "not-found", "Партнёр не найден")
    return p


@router.post(
    "/objects/{object_id}/movein/items",
    response_model=MoveinOut,
    status_code=201,
    summary="Добавить позицию",
)
async def add_item(
    object_id: uuid.UUID, body: ItemIn, current: Auth, request: Request, db: DbSession
) -> MoveinOut:
    access, cfg = await _editable(db, current, object_id)
    kit = await _kit(db, object_id)
    room = await db.scalar(
        select(MoveinItem).where(MoveinItem.kit_id == kit.id, MoveinItem.room_key == body.room_key)
    )
    if room is None:
        rooms, _ = await service.rooms_of(db, access.obj)
        match = next((r for r in rooms if r["key"] == body.room_key), None)
        if match is None:
            raise Problem(404, "room-not-found", "Такого помещения нет")
        room_name, room_type = str(match["name"]), str(match["type"])
    else:
        room_name, room_type = room.room_name, room.room_type
    partner = await _partner(db, body.partner_id)
    item = MoveinItem(
        id=uuid7(),
        kit_id=kit.id,
        room_key=body.room_key,
        room_name=room_name[:60],
        room_type=room_type,
        category=body.category,
        title=body.title.strip(),
        qty=body.qty,
        price_kop=body.price_kop,
        source="manual",
        state="approved" if access.is_customer else "proposed",
        sort=1000,
    )
    service.apply_partner(item, partner)
    if body.link:
        item.link = body.link
    db.add(item)
    audit(
        db,
        entity_type="object",
        entity_id=object_id,
        action="movein.item_added",
        actor_id=current.id,
        ip=client_ip(request),
        new={"title": item.title, "price_kop": item.price_kop},
    )
    await db.commit()
    return await _out(db, access, current, cfg)


class ItemPatch(BaseModel):
    qty: int | None = Field(default=None, ge=1, le=100)
    state: str | None = None
    price_kop: int | None = Field(default=None, ge=0, le=10**11)
    title: str | None = Field(default=None, min_length=2, max_length=300)
    # Сменить партнёра: ссылка пересоберётся по его шаблону. 'none' в partner_clear — без партнёра.
    partner_id: uuid.UUID | None = None
    partner_clear: bool = False
    link: str | None = Field(default=None, max_length=1000, pattern=URL_RX)
    visible: bool | None = None

    @field_validator("state")
    @classmethod
    def _state(cls, v: str | None) -> str | None:
        if v is not None and v not in ITEM_STATES:
            raise ValueError("Состояние: proposed, approved или bought")
        return v


async def _item(db: DbSession, current: CurrentUser, item_id: uuid.UUID):  # type: ignore[no-untyped-def]
    item = await db.get(MoveinItem, item_id)
    if item is None:
        raise Problem(404, "not-found", "Позиция не найдена")
    kit = await db.get(MoveinKit, item.kit_id)
    assert kit is not None
    return item, kit


@router.put("/movein/items/{item_id}", response_model=MoveinOut, summary="Изменить позицию")
async def put_item(
    item_id: uuid.UUID, body: ItemPatch, current: Auth, request: Request, db: DbSession
) -> MoveinOut:
    item, kit = await _item(db, current, item_id)
    access, cfg = await _editable(db, current, kit.object_id)
    old = {"state": item.state, "qty": item.qty, "price_kop": item.price_kop}
    if body.qty is not None:
        item.qty = body.qty
    if body.state is not None:
        item.state = body.state
    if body.title is not None:
        item.title = body.title.strip()
    if body.price_kop is not None:
        item.price_kop = body.price_kop
    if body.visible is not None:
        item.visible = body.visible
    if body.partner_clear:
        service.apply_partner(item, None)
    elif body.partner_id is not None:
        partner = await _partner(db, body.partner_id)
        service.apply_partner(item, partner)
        if item.source == "lux":
            item.source, item.lux_item_id = "template", None
    if body.link is not None:
        item.link = body.link
    kit.updated_at = func.now()
    audit(
        db,
        entity_type="object",
        entity_id=kit.object_id,
        action="movein.item_changed",
        actor_id=current.id,
        ip=client_ip(request),
        old=old,
        new={"state": item.state, "qty": item.qty, "price_kop": item.price_kop},
    )
    await db.commit()
    return await _out(db, access, current, cfg)


@router.delete("/movein/items/{item_id}", response_model=MoveinOut, summary="Убрать позицию")
async def delete_item(
    item_id: uuid.UUID, current: Auth, request: Request, db: DbSession
) -> MoveinOut:
    item, kit = await _item(db, current, item_id)
    access, cfg = await _editable(db, current, kit.object_id)
    audit(
        db,
        entity_type="object",
        entity_id=kit.object_id,
        action="movein.item_removed",
        actor_id=current.id,
        ip=client_ip(request),
        old={"title": item.title},
    )
    await db.delete(item)
    await db.commit()
    return await _out(db, access, current, cfg)


class GoOut(BaseModel):
    url: str


@router.post(
    "/movein/items/{item_id}/go",
    response_model=GoOut,
    summary="Ссылка на позицию у партнёра (считаем переходы)",
)
async def go(item_id: uuid.UUID, current: Auth, db: DbSession) -> GoOut:
    item, kit = await _item(db, current, item_id)
    await _access(db, current, kit.object_id)
    if item.partner_id is not None:
        p = await db.get(HomePartner, item.partner_id)
        if p is None or not p.is_active:
            raise Problem(409, "partner-off", "Партнёр больше не работает с нами")
    if not item.link:
        raise Problem(404, "no-link", "Ссылки на эту позицию нет")
    item.clicks += 1
    await db.commit()
    return GoOut(url=item.link)


# ---------- картинки комнат с мебелью ----------


class RenderIn(BaseModel):
    room_key: str = Field(min_length=1, max_length=20)


@router.post(
    "/objects/{object_id}/movein/renders",
    response_model=MoveinOut,
    summary="Нарисовать комнату с мебелью",
)
async def order_render(
    object_id: uuid.UUID, body: RenderIn, current: Auth, request: Request, db: DbSession
) -> MoveinOut:
    access, cfg = await _editable(db, current, object_id)
    if not ai_settings.image_chain(await ai_settings.load(db)):
        raise Problem(409, "renderer-off", "Нейросеть для картинок не подключена")
    kit = await _kit(db, object_id)
    items = list(
        (
            await db.execute(
                select(MoveinItem)
                .where(MoveinItem.kit_id == kit.id, MoveinItem.room_key == body.room_key)
                .order_by(MoveinItem.sort)
            )
        ).scalars()
    )
    if not items:
        raise Problem(404, "room-not-found", "В этой комнате нет позиций")
    busy = await db.scalar(
        select(MoveinRender.id).where(
            MoveinRender.kit_id == kit.id,
            MoveinRender.room_key == body.room_key,
            MoveinRender.status.in_(["queued", "running"]),
        )
    )
    if busy:
        raise Problem(409, "render-busy", "Картинка этой комнаты уже рисуется")
    if not access.is_admin and await _renders_used(db, kit.id) >= cfg.renders_per_object:
        raise Problem(
            409,
            "render-limit",
            "Картинки с мебелью закончились",
            "Напишите менеджеру — он дорисует нужные комнаты.",
        )
    project = await db.scalar(select(DesignProject).where(DesignProject.object_id == object_id))
    rooms, _ = await service.rooms_of(db, access.obj)
    room = next((r for r in rooms if r["key"] == body.room_key), None) or {
        "key": body.room_key,
        "name": items[0].room_name,
        "type": items[0].room_type,
        "area": 15,
    }
    mats = {str(m.id): m for m in await design.active_materials(db)}
    db.add(
        MoveinRender(
            id=uuid7(),
            kit_id=kit.id,
            room_key=body.room_key,
            status="queued",
            prompt=service.render_brief(project, room, mats, items),
        )
    )
    audit(
        db,
        entity_type="object",
        entity_id=object_id,
        action="movein.render_ordered",
        actor_id=current.id,
        ip=client_ip(request),
        new={"room_key": body.room_key},
    )
    await db.commit()
    return await _out(db, access, current, cfg)


# ---------- передать менеджеру ----------


@router.post(
    "/objects/{object_id}/movein/manager",
    response_model=MoveinOut,
    summary="Передать комплект менеджеру",
)
async def to_manager(
    object_id: uuid.UUID, current: Auth, request: Request, db: DbSession
) -> MoveinOut:
    access, cfg = await _editable(db, current, object_id)
    if not cfg.manager_order:
        raise Problem(409, "manager-off", "Заказ через менеджера сейчас выключен")
    kit = await _kit(db, object_id)
    if kit.furniture_order_id:
        o = await db.get(FurnitureOrder, kit.furniture_order_id)
        if o is not None and o.status != "cancelled":
            raise Problem(409, "already-handed", "Комплект уже у менеджера")
    has_items = await db.scalar(
        select(MoveinItem.id)
        .where(MoveinItem.kit_id == kit.id, MoveinItem.state != "bought")
        .limit(1)
    )
    if not has_items:
        raise Problem(422, "empty-kit", "В комплекте нечего заказывать")
    obj = access.obj
    order = await service.hand_to_manager(db, kit, obj, current.id)
    to = (
        [order.manager_id]
        if order.manager_id
        else await notes.platform_staff_ids(db, MANAGER_ROLES)
    )
    notes.notify(
        db,
        to,
        "furniture_requested",
        number=order.number,
        address=obj.address_text,
        url=notes.url("/lux"),
    )
    audit(
        db,
        entity_type="object",
        entity_id=object_id,
        action="movein.handed",
        actor_id=current.id,
        ip=client_ip(request),
        new={"order_id": order.id},
    )
    await db.commit()
    return await _out(db, access, current, cfg)


# ---------- админка ----------


@router.get("/admin/movein/config", response_model=C.MoveinConfig, summary="Настройки (админ)")
async def get_config(current: PlatformAdmin, db: DbSession) -> C.MoveinConfig:
    return await C.load(db)


@router.put("/admin/movein/config", response_model=C.MoveinConfig, summary="Настройки (админ)")
async def put_config(
    body: C.MoveinConfig, current: PlatformAdmin, request: Request, db: DbSession
) -> C.MoveinConfig:
    old = (await C.load(db)).model_dump(mode="json")
    await C.save(db, body)
    audit(
        db,
        entity_type="site_setting",
        entity_id=None,
        action="movein.config",
        actor_id=current.id,
        ip=client_ip(request),
        old=old,
        new=body.model_dump(mode="json"),
    )
    await db.commit()
    return body


class AdminPartnerIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    categories: list[str] = Field(min_length=1, max_length=len(CATEGORIES))
    site_url: str | None = Field(default=None, max_length=500, pattern=URL_RX)
    link_template: str = Field(min_length=10, max_length=1000, pattern=r"^https://")
    ad_label: str | None = Field(default=None, max_length=300)
    perk: str | None = Field(default=None, max_length=200)
    note: str | None = Field(default=None, max_length=4000)
    sort: int = Field(default=100, ge=0, le=10000)
    is_active: bool = True

    @field_validator("categories")
    @classmethod
    def _cats(cls, v: list[str]) -> list[str]:
        for c in v:
            if c not in CATEGORIES:
                raise ValueError(f"Неизвестная категория {c!r}")
        return [c for c in CATEGORIES if c in v]

    @field_validator("ad_label", "perk", "note", "site_url")
    @classmethod
    def _strip(cls, v: str | None) -> str | None:
        v = (v or "").strip()
        return v or None


class AdminPartnerOut(PartnerOut):
    link_template: str
    note: str | None
    sort: int
    is_active: bool
    # Сколько раз заказчики переходили к партнёру и сколько позиций у него в комплектах.
    clicks: int
    items: int
    example_link: str


async def _admin_partners(db: DbSession) -> list[AdminPartnerOut]:
    stats = {
        pid: (int(c or 0), int(n or 0))
        for pid, c, n in (
            await db.execute(
                select(MoveinItem.partner_id, func.sum(MoveinItem.clicks), func.count())
                .where(MoveinItem.partner_id.is_not(None))
                .group_by(MoveinItem.partner_id)
            )
        ).all()
    }
    rows = await db.execute(select(HomePartner).order_by(HomePartner.sort, HomePartner.name))
    return [
        AdminPartnerOut(
            **_partner_out(p).model_dump(),
            link_template=p.link_template,
            note=p.note,
            sort=p.sort,
            is_active=p.is_active,
            clicks=stats.get(p.id, (0, 0))[0],
            items=stats.get(p.id, (0, 0))[1],
            example_link=partner_link(p.link_template, "диван"),
        )
        for p in rows.scalars()
    ]


@router.get(
    "/admin/movein/partners", response_model=list[AdminPartnerOut], summary="Партнёры (админ)"
)
async def admin_partners(current: PlatformAdmin, db: DbSession) -> list[AdminPartnerOut]:
    return await _admin_partners(db)


def _apply(p: HomePartner, body: AdminPartnerIn) -> None:
    for k, v in body.model_dump().items():
        setattr(p, k, v)


@router.post(
    "/admin/movein/partners",
    response_model=list[AdminPartnerOut],
    status_code=201,
    summary="Добавить партнёра (админ)",
)
async def admin_add_partner(
    body: AdminPartnerIn, current: PlatformAdmin, request: Request, db: DbSession
) -> list[AdminPartnerOut]:
    p = HomePartner(id=uuid7())
    _apply(p, body)
    db.add(p)
    audit(
        db,
        entity_type="home_partner",
        entity_id=p.id,
        action="movein.partner_added",
        actor_id=current.id,
        ip=client_ip(request),
        new={"name": p.name, "categories": p.categories},
    )
    await db.commit()
    return await _admin_partners(db)


@router.put(
    "/admin/movein/partners/{partner_id}",
    response_model=list[AdminPartnerOut],
    summary="Изменить партнёра (админ)",
)
async def admin_put_partner(
    partner_id: uuid.UUID,
    body: AdminPartnerIn,
    current: PlatformAdmin,
    request: Request,
    db: DbSession,
) -> list[AdminPartnerOut]:
    p = await db.get(HomePartner, partner_id)
    if p is None:
        raise Problem(404, "not-found", "Партнёр не найден")
    old = {"name": p.name, "categories": p.categories, "is_active": p.is_active}
    _apply(p, body)
    audit(
        db,
        entity_type="home_partner",
        entity_id=p.id,
        action="movein.partner_changed",
        actor_id=current.id,
        ip=client_ip(request),
        old=old,
        new={"name": p.name, "categories": p.categories, "is_active": p.is_active},
    )
    await db.commit()
    return await _admin_partners(db)
