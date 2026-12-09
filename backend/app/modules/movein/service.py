"""«Заезжай и живи»: сборка комплекта по комнатам, предложение после приёмки, передача
комплекта менеджеру (путь «Люкс») и описание комнаты с мебелью для нейросети."""

import json
import uuid
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ids import uuid7
from app.core.security import utcnow
from app.domain import modules as M
from app.domain.design import ROOM_TYPES
from app.domain.movein import DEFAULT_ROOMS, TEMPLATES, partner_link, tier_price_kop
from app.models import (
    DesignMaterial,
    DesignProject,
    FurnitureItem,
    FurnitureOrder,
    FurnitureOrderItem,
    HomePartner,
    MoveinItem,
    MoveinKit,
    RepairObject,
    Stage,
)
from app.models.enums import ConsentType, StageStatus
from app.modules.ai import privacy
from app.modules.movein.config import MoveinConfig
from app.modules.notifications import service as notes

FINISHED = {StageStatus.accepted, StageStatus.paid}
# Сколько позиций комнаты описываем нейросети: больше она всё равно не нарисует.
MAX_FURNISH = 12


async def active_partners(db: AsyncSession) -> list[HomePartner]:
    rows = await db.execute(
        select(HomePartner)
        .where(HomePartner.is_active.is_(True))
        .order_by(HomePartner.sort, HomePartner.name)
    )
    return list(rows.scalars())


def pick_partner(partners: list[HomePartner], category: str) -> HomePartner | None:
    return next((p for p in partners if category in (p.categories or [])), None)


def apply_partner(item: MoveinItem, partner: HomePartner | None) -> None:
    item.partner_id = partner.id if partner else None
    item.link = partner_link(partner.link_template, item.title) if partner else None


async def rooms_of(db: AsyncSession, obj: RepairObject) -> tuple[list[dict[str, Any]], str]:
    """Комнаты из дизайн-проекта и его стиль; без проекта — типовая квартира."""
    p = await db.scalar(select(DesignProject).where(DesignProject.object_id == obj.id))
    rooms = [r for r in (p.rooms if p else []) if r.get("type") in ROOM_TYPES]
    return (rooms or [dict(r) for r in DEFAULT_ROOMS]), (p.style if p else "minimal")


async def _lux_pick(
    db: AsyncSession, category: str, style: str, used: set[uuid.UUID]
) -> FurnitureItem | None:
    """Позиция каталога «Люкс» для «Премиума»: сначала в стиле проекта, затем любая."""
    rows = (
        await db.execute(
            select(FurnitureItem)
            .where(FurnitureItem.is_active.is_(True), FurnitureItem.category == category)
            .order_by(FurnitureItem.price_rub_kop)
        )
    ).scalars()
    items = [i for i in rows if i.id not in used]
    return next((i for i in items if style in (i.styles or [])), None) or next(iter(items), None)


async def build(
    db: AsyncSession, kit: MoveinKit, obj: RepairObject, cfg: MoveinConfig, tier: str
) -> None:
    """Собирает комплект заново на уровне ``tier``. Что заказчик уже утвердил, купил или добавил
    сам, остаётся как есть; предложенные позиции из шаблона заменяются."""
    kit.tier = tier
    kept = list(
        (
            await db.execute(
                select(MoveinItem).where(
                    MoveinItem.kit_id == kit.id,
                    (MoveinItem.state != "proposed") | (MoveinItem.source == "manual"),
                )
            )
        ).scalars()
    )
    await db.execute(
        delete(MoveinItem).where(
            MoveinItem.kit_id == kit.id,
            MoveinItem.state == "proposed",
            MoveinItem.source != "manual",
        )
    )
    have = {(i.room_key, i.category, i.title) for i in kept}
    have_tpl = {(i.room_key, i.sort) for i in kept if i.source != "manual"}
    rooms, style = await rooms_of(db, obj)
    partners = await active_partners(db)
    used: set[uuid.UUID] = {i.lux_item_id for i in kept if i.lux_item_id}
    for room in rooms:
        for n, tpl in enumerate(TEMPLATES.get(str(room["type"]), [])):
            sort = n + 1
            if (str(room["key"]), sort) in have_tpl or (
                str(room["key"]),
                tpl["cat"],
                tpl["title"],
            ) in have:
                continue
            item = MoveinItem(
                id=uuid7(),
                kit_id=kit.id,
                room_key=str(room["key"]),
                room_name=str(room["name"])[:60],
                room_type=str(room["type"]),
                category=tpl["cat"],
                title=tpl["title"],
                qty=tpl.get("qty", 1),
                price_kop=tier_price_kop(tpl["rub"], tier, cfg.tier_factors),
                source="template",
                state="proposed",
                visible=tpl.get("visible", True),
                sort=sort,
            )
            lux = (
                await _lux_pick(db, tpl["lux"], style, used)
                if tier == "premium" and tpl.get("lux")
                else None
            )
            if lux is not None:
                used.add(lux.id)
                item.source = "lux"
                item.lux_item_id = lux.id
                item.title = f"{tpl['title']}: {lux.title}"[:300]
                item.price_kop = lux.price_rub_kop
                item.image_url = lux.image_url
            else:
                apply_partner(item, pick_partner(partners, tpl["cat"]))
            db.add(item)


async def get_or_create_kit(
    db: AsyncSession, obj: RepairObject, cfg: MoveinConfig, by: uuid.UUID | None, tier: str
) -> tuple[MoveinKit, bool]:
    kit = await db.scalar(select(MoveinKit).where(MoveinKit.object_id == obj.id).with_for_update())
    if kit is not None:
        return kit, False
    kit = MoveinKit(id=uuid7(), object_id=obj.id, tier=tier, created_by=by)
    db.add(kit)
    await db.flush()
    await build(db, kit, obj, cfg, tier)
    return kit, True


async def all_stages_finished(db: AsyncSession, object_id: uuid.UUID) -> bool:
    statuses = list(
        (await db.execute(select(Stage.status).where(Stage.object_id == object_id))).scalars()
    )
    return bool(statuses) and all(s in FINISHED for s in statuses)


async def offer_after_acceptance(db: AsyncSession, obj: RepairObject, cfg: MoveinConfig) -> bool:
    """После приёмки последнего этапа: готовим подборку и зовём заказчика посмотреть.

    Один раз на объект. СМС — только тем, кто согласился на рекламные сообщения.
    """
    if not (cfg.enabled and cfg.offer_after_acceptance and M.is_on(obj.modules, "movein")):
        return False
    await db.flush()
    if not await all_stages_finished(db, obj.id):
        return False
    kit, _ = await get_or_create_kit(db, obj, cfg, None, "comfort")
    if kit.offered_at is not None:
        return False
    kit.offered_at = utcnow()
    if cfg.sms_after_acceptance:
        from app.modules.auth.service import has_active_consent

        if await has_active_consent(db, obj.customer_id, ConsentType.marketing):
            notes.notify(
                db,
                [obj.customer_id],
                "movein_offer",
                url=notes.url(f"/objects/{obj.id}/movein"),
            )
    return True


def render_brief(
    project: DesignProject | None,
    room: dict[str, Any],
    mats: dict[str, DesignMaterial],
    items: list[MoveinItem],
) -> str:
    """Обезличенное описание комнаты с мебелью для нейросети (как у картинок дизайна)."""
    from app.modules.design import service as design

    if project is not None and any(r.get("key") == room["key"] for r in project.rooms):
        brief = design.room_brief(project, design.Room(**room), mats)
        style = project.style
    else:
        brief = {"type": room["type"], "area_m2": float(room.get("area") or 15), "finishes": {}}
        style = project.style if project else "minimal"
    out = privacy.brief_for_ai(style, brief)
    furnish = []
    for i in items:
        if i.visible and i.state != "removed":
            title = privacy.scrub(i.title)[:80]
            furnish.append(f"{title} ×{i.qty}" if i.qty > 1 else title)
    out["furnish"] = furnish[:MAX_FURNISH]
    return json.dumps(out, ensure_ascii=False)


async def hand_to_manager(
    db: AsyncSession, kit: MoveinKit, obj: RepairObject, by: uuid.UUID
) -> FurnitureOrder:
    """Весь комплект (утверждённые позиции, а если их нет — все некупленные) уходит менеджеру
    заказом мебели «Люкс»: менеджер готовит предложение, дальше — обычный путь заказа."""
    from app.modules.lux import service as lux

    items = list(
        (
            await db.execute(
                select(MoveinItem)
                .where(MoveinItem.kit_id == kit.id, MoveinItem.state != "bought")
                .order_by(MoveinItem.room_key, MoveinItem.sort)
            )
        ).scalars()
    )
    chosen = [i for i in items if i.state == "approved"] or items
    order = FurnitureOrder(
        id=uuid7(),
        object_id=obj.id,
        number=await lux.next_number(db),
        status="requested",
        manager_id=obj.lux_manager_id,
        submitted_at=utcnow(),
        customer_note="Комплект «Заезжай и живи»: подобрать и привезти всё по списку.",
    )
    db.add(order)
    await db.flush()
    for i in chosen:
        db.add(
            FurnitureOrderItem(
                id=uuid7(),
                order_id=order.id,
                item_id=i.lux_item_id,
                title=i.title,
                wish=None if i.lux_item_id else f"Категория: {i.category}",
                link=(i.link or None) if i.link and len(i.link) <= 500 else None,
                room=i.room_name,
                qty=i.qty,
                estimate_kop=i.price_kop,
            )
        )
    lux.event(db, order, "status", "Комплект «Заезжай и живи» передан менеджеру", by)
    kit.furniture_order_id = order.id
    kit.handed_at = utcnow()
    return order
