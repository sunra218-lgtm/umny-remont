"""Пакеты дизайна, правки через Миру и «Утвердить дизайн».

Как это работает для клиента:

1. В тариф входит сколько-то вариантов дизайна, картинок и правок (админка → «Дизайн и
   контент»). Не хватило — клиент покупает пакет дизайна («Базовый», «Расширенный», «Ещё одна
   правка»). Оплата — обычный счёт платформы, как выезды приёмщика (``platform_charges``,
   ``kind = design``). После оплаты пакет прибавляется к лимитам объекта.
2. Правка: клиент выбирает вариант (стиль), пишет Мире своими словами, что поменять, —
   нейросеть перерисовывает комнаты этого варианта. Каждая следующая правка учитывает прежние
   (их тексты уходят в описание картинки). Картинки правки тратят одну правку, а не картинки.
3. «Утвердить дизайн» фиксирует выбранный вариант как итоговый: отделку и картинки больше не
   меняем, пока клиент не нажмёт «Вернуть на доработку». Бригаду, смету и ролик — можно.

Выключатели — админка → «Функции»: пакеты (``packs_on``) и правки с утверждением
(``revisions_on``). Выключено — кнопок нет, купленное остаётся.

В нейросеть уходит только текст правки, очищенный от телефонов, почты, адресов и имени
клиента (``privacy``), — без адреса и данных объекта.
"""

import json
import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import ObjectAccess, load_object
from app.core.audit import audit
from app.core.deps import Auth, CurrentUser, DbSession, PlatformAdmin, client_ip
from app.core.ids import uuid7
from app.core.problems import Problem
from app.core.security import utcnow
from app.domain import modules
from app.models import (
    DesignPack,
    DesignProject,
    DesignRender,
    DesignRevision,
    PlatformCharge,
    User,
)
from app.modules.ai import privacy
from app.modules.ai import settings as ai_settings
from app.modules.design import quota as Q
from app.modules.design import service
from app.modules.design.service import Room

router = APIRouter(tags=["design"])

KIND = "design"  # platform_charges.kind
MAX_WISHES = 5


# ---------- правки в описании картинки ----------


async def wishes(db: AsyncSession, p: DesignProject, style: str | None = None) -> list[str]:
    """Тексты правок к варианту (стилю) — от старых к новым, не больше пяти последних."""
    rows = (
        (
            await db.execute(
                select(DesignRevision.text)
                .where(
                    DesignRevision.project_id == p.id,
                    DesignRevision.style == (style or p.style),
                )
                .order_by(DesignRevision.created_at)
            )
        )
        .scalars()
        .all()
    )
    return list(rows)[-MAX_WISHES:]


def add_wishes(brief: dict[str, Any], texts: list[str]) -> dict[str, Any]:
    return {**brief, "wishes": texts} if texts else brief


def clean_wish(text: str, user: User | None) -> str:
    names = (user.full_name,) if user is not None and getattr(user, "full_name", None) else ()
    cleaned = privacy.forget_names(privacy.scrub(text.strip()), *names)
    return " ".join(cleaned.split())[:300]


# ---------- покупка пакета ----------


class ChargeLink(BaseModel):
    id: uuid.UUID
    amount_minor: int
    currency: str
    pay_url: str | None
    expires_at: datetime | None


async def _vat(db: AsyncSession) -> float:
    from app.modules.nadzor import tariffs as T

    cfg = await T.load_config(db)
    country = cfg.countries.get("RU")
    return float(country.vat_pct) if country is not None else 0.0


@router.post(
    "/objects/{object_id}/design/packs/{key}",
    response_model=ChargeLink,
    status_code=201,
    summary="Купить пакет дизайна",
)
async def buy_pack(
    object_id: uuid.UUID, key: str, current: Auth, request: Request, db: DbSession
) -> ChargeLink:
    from app.modules.payments import terminal as pay_terminal
    from app.modules.payments.bank import ChargeItem

    access = await load_object(db, current, object_id, lock=True)
    if not access.is_customer:
        raise Problem(403, "forbidden", "Пакет дизайна покупает заказчик")
    modules.require(access.obj, "design")
    if access.obj.soul:
        raise Problem(409, "soul", "В «Ремонте с душой» дизайн ведёт дизайнер-человек")
    cfg = await Q.load(db)
    pk = Q.pack(cfg, key)
    if not cfg.packs_on or pk is None or not pk.on:
        raise Problem(404, "pack-not-found", "Такого пакета дизайна нет")
    amount = pk.price_rub * 100
    # Повторное нажатие на тот же пакет отдаёт тот же живой счёт.
    existing = (
        await db.execute(
            select(DesignPack, PlatformCharge)
            .join(PlatformCharge, PlatformCharge.id == DesignPack.charge_id)
            .where(
                DesignPack.object_id == object_id,
                DesignPack.pack_key == key,
                DesignPack.status == "pending",
                PlatformCharge.status == "pending",
                PlatformCharge.amount_minor == amount,
                PlatformCharge.expires_at > utcnow(),
            )
            .order_by(PlatformCharge.created_at.desc())
            .limit(1)
        )
    ).first()
    if existing is not None:
        charge = existing[1]
        return ChargeLink(
            id=charge.id,
            amount_minor=charge.amount_minor,
            currency=charge.currency,
            pay_url=charge.pay_url,
            expires_at=charge.expires_at,
        )
    name = f"Пакет дизайна «{pk.title}»"
    charge = PlatformCharge(
        kind=KIND,
        payer_id=current.id,
        amount_minor=amount,
        currency="RUB",
        purpose=f"{name}. {access.obj.address_text}"[:300],
        period=1,
        status="pending",
        object_id=object_id,
    )
    db.add(charge)
    await db.flush()
    db.add(
        DesignPack(
            id=uuid7(),
            object_id=object_id,
            charge_id=charge.id,
            pack_key=pk.key,
            title=pk.title,
            price_minor=amount,
            variants=pk.variants,
            images=pk.images,
            revisions=pk.revisions,
            videos=pk.videos,
            status="pending",
            bought_by=current.id,
        )
    )
    from app.modules.nadzor.router import CHARGE_TTL

    bank = await pay_terminal.charge_bank(db)
    result = await bank.create_charge(
        charge.id,
        amount,
        charge.purpose,
        ChargeItem(name, amount, await _vat(db), current.user.phone),
    )
    charge.bank_payload = {**(charge.bank_payload or {}), **pay_terminal.charge_meta(bank)}
    charge.bank_op_id = result.bank_op_id
    charge.pay_url = result.pay_url
    charge.expires_at = min(result.expires_at, utcnow() + CHARGE_TTL)
    audit(
        db,
        entity_type="platform_charge",
        entity_id=charge.id,
        action="charge.created",
        actor_id=current.id,
        ip=client_ip(request),
        new={"kind": KIND, "pack": pk.key, "amount_minor": amount},
    )
    await db.commit()
    return ChargeLink(
        id=charge.id,
        amount_minor=amount,
        currency="RUB",
        pay_url=charge.pay_url,
        expires_at=charge.expires_at,
    )


async def on_charge(db: AsyncSession, charge: PlatformCharge, status: str) -> None:
    """Банк ответил по счёту пакета: paid — пакет прибавляется к лимитам, refunded — вычитается,
    failed — счёт не оплачен."""
    row = (
        await db.execute(
            select(DesignPack).where(DesignPack.charge_id == charge.id).with_for_update()
        )
    ).scalar_one_or_none()
    if row is not None:
        row.status = status


# ---------- правки через Миру ----------


class RevisionIn(BaseModel):
    text: str = Field(min_length=3, max_length=1000)
    # Одна комната; без неё — весь вариант (все комнаты).
    room_key: str | None = Field(default=None, max_length=40)


class RevisionOut(BaseModel):
    id: uuid.UUID
    style: str
    room_key: str | None
    text: str
    created_at: datetime
    # queued — рисуется; done — готово; failed — нейросеть не нарисовала (правка не списана).
    status: str


async def _revisions(db: AsyncSession, p: DesignProject) -> list[RevisionOut]:
    revs = (
        (
            await db.execute(
                select(DesignRevision)
                .where(DesignRevision.project_id == p.id)
                .order_by(DesignRevision.created_at.desc())
                .limit(30)
            )
        )
        .scalars()
        .all()
    )
    if not revs:
        return []
    states: dict[uuid.UUID, list[str]] = {}
    for rid, st in (
        await db.execute(
            select(DesignRender.revision_id, DesignRender.status).where(
                DesignRender.revision_id.in_([r.id for r in revs])
            )
        )
    ).all():
        states.setdefault(rid, []).append(st)

    def status(rid: uuid.UUID) -> str:
        sts = states.get(rid, [])
        if sts and all(s == "failed" for s in sts):
            return "failed"
        if any(s in ("queued", "running") for s in sts):
            return "queued"
        return "done"

    return [
        RevisionOut(
            id=r.id,
            style=r.style,
            room_key=r.room_key,
            text=r.text,
            created_at=r.created_at,
            status=status(r.id),
        )
        for r in revs
    ]


async def _project_for_edit(
    db: AsyncSession, current: CurrentUser, object_id: uuid.UUID
) -> tuple[DesignProject, ObjectAccess]:
    access = await load_object(db, current, object_id, lock=True)
    if not (access.is_customer or access.is_admin or access.is_designer):
        raise Problem(403, "forbidden", "Правки дизайна вносит заказчик")
    modules.require(access.obj, "design")
    if access.obj.soul:
        raise Problem(409, "soul", "В «Ремонте с душой» правки вносит дизайнер-человек")
    p = (
        await db.execute(select(DesignProject).where(DesignProject.object_id == object_id))
    ).scalar_one_or_none()
    if p is None:
        raise Problem(404, "not-found", "Сначала выберите стиль")
    return p, access


@router.get(
    "/objects/{object_id}/design/revisions",
    response_model=list[RevisionOut],
    summary="Правки дизайна",
)
async def list_revisions(object_id: uuid.UUID, current: Auth, db: DbSession) -> list[RevisionOut]:
    await load_object(db, current, object_id)
    p = (
        await db.execute(select(DesignProject).where(DesignProject.object_id == object_id))
    ).scalar_one_or_none()
    return await _revisions(db, p) if p else []


@router.post(
    "/objects/{object_id}/design/revisions",
    response_model=list[RevisionOut],
    status_code=201,
    summary="Правка: Мира перерисует выбранный вариант",
)
async def post_revision(
    object_id: uuid.UUID, body: RevisionIn, current: Auth, request: Request, db: DbSession
) -> list[RevisionOut]:
    p, access = await _project_for_edit(db, current, object_id)
    cfg, tariff, limits, used = await Q.for_object(db, access.obj, p)
    if not cfg.revisions_on:
        raise Problem(409, "revisions-off", "Правки через Миру сейчас выключены")
    if p.finalized_at is not None:
        raise Problem(
            409,
            "design-final",
            "Дизайн утверждён",
            "Чтобы что-то поменять, нажмите «Вернуть на доработку».",
        )
    if not ai_settings.image_chain(await ai_settings.load(db)):
        raise Problem(409, "renderer-off", "Нейросеть для картинок не подключена")
    rooms = [Room(**r) for r in p.rooms]
    if body.room_key is not None:
        rooms = [r for r in rooms if r.key == body.room_key]
        if not rooms:
            raise Problem(404, "room-not-found", "Такого помещения нет в проекте")
    if not rooms:
        raise Problem(409, "no-rooms", "Сначала добавьте комнаты")
    if p.style not in used.styles:
        raise Problem(
            409,
            "variant-not-drawn",
            "Сначала нарисуйте этот вариант",
            "Правка меняет уже нарисованный вариант. Нажмите «Нарисовать» хотя бы для одной "
            "комнаты.",
        )
    busy = (
        await db.execute(
            select(DesignRender.id)
            .where(
                DesignRender.project_id == p.id,
                DesignRender.status.in_(("queued", "running")),
            )
            .limit(1)
        )
    ).first()
    if busy is not None:
        raise Problem(409, "render-busy", "Мира ещё рисует — дождитесь картинок и пишите правку")
    if not access.is_admin and cfg.on and used.revisions >= limits.revisions:
        more = (
            " Докупите пакет «Ещё одна правка» или другой пакет дизайна на этой странице."
            if cfg.packs_on and any(x.on and x.revisions for x in cfg.packs)
            else " Нужно больше — напишите куратору."
        )
        raise Problem(
            429,
            "design-revisions-limit",
            "Правки закончились" if limits.revisions else "Правки не входят в тариф",
            f"Правок доступно: {limits.revisions}, использовано {used.revisions}." + more,
        )
    text = clean_wish(body.text, current.user)
    if len(text) < 3:
        raise Problem(422, "validation-error", "Напишите, что поменять")
    rev = DesignRevision(
        id=uuid7(),
        project_id=p.id,
        style=p.style,
        version=p.version,
        room_key=body.room_key,
        text=text,
        created_by=current.id,
    )
    db.add(rev)
    await db.flush()
    texts = await wishes(db, p)
    mats = {str(m.id): m for m in await service.active_materials(db)}
    # Фото выбранных товаров как образец — так же, как в обычной картинке комнаты.
    refs_mode = (await ai_settings.load(db)).photo_refs
    approved = service.approved_slots(p)
    for room in rooms:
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
                revision_id=rev.id,
                status="queued",
                prompt=json.dumps(
                    add_wishes(privacy.brief_for_ai(p.style, brief, ref_slots), texts),
                    ensure_ascii=False,
                ),
            )
        )
    audit(
        db,
        entity_type="design_project",
        entity_id=p.id,
        action="design.revision",
        actor_id=current.id,
        ip=client_ip(request),
        new={"style": p.style, "room_key": body.room_key, "rooms": len(rooms)},
    )
    await db.commit()
    return await _revisions(db, p)


# ---------- «Утвердить дизайн» ----------


class FinalOut(BaseModel):
    finalized_at: datetime | None
    style: str


@router.post(
    "/objects/{object_id}/design/finalize",
    response_model=FinalOut,
    summary="Утвердить дизайн: выбранный вариант — итоговый",
)
async def finalize(
    object_id: uuid.UUID, current: Auth, request: Request, db: DbSession
) -> FinalOut:
    p, access = await _project_for_edit(db, current, object_id)
    if not (access.is_customer or access.is_admin):
        raise Problem(403, "forbidden", "Дизайн утверждает заказчик")
    cfg = await Q.load(db)
    if not cfg.revisions_on:
        raise Problem(409, "revisions-off", "Утверждение дизайна сейчас выключено")
    done = (
        await db.execute(
            select(DesignRender.id)
            .where(
                DesignRender.project_id == p.id,
                DesignRender.style == p.style,
                DesignRender.status == "done",
            )
            .limit(1)
        )
    ).first()
    if done is None:
        raise Problem(409, "variant-not-drawn", "Сначала нарисуйте вариант, который утверждаете")
    if p.finalized_at is None:
        p.finalized_at, p.finalized_by = utcnow(), current.id
        audit(
            db,
            entity_type="design_project",
            entity_id=p.id,
            action="design.finalized",
            actor_id=current.id,
            ip=client_ip(request),
            new={"style": p.style, "version": p.version},
        )
        await db.commit()
    return FinalOut(finalized_at=p.finalized_at, style=p.style)


@router.post(
    "/objects/{object_id}/design/reopen",
    response_model=FinalOut,
    summary="Вернуть дизайн на доработку",
)
async def reopen(object_id: uuid.UUID, current: Auth, request: Request, db: DbSession) -> FinalOut:
    p, access = await _project_for_edit(db, current, object_id)
    if not (access.is_customer or access.is_admin):
        raise Problem(403, "forbidden", "Вернуть на доработку может заказчик")
    if p.finalized_at is not None:
        p.finalized_at, p.finalized_by = None, None
        audit(
            db,
            entity_type="design_project",
            entity_id=p.id,
            action="design.reopened",
            actor_id=current.id,
            ip=client_ip(request),
        )
        await db.commit()
    return FinalOut(finalized_at=None, style=p.style)


# ---------- админка ----------


class PurchaseRow(BaseModel):
    id: uuid.UUID
    object_id: uuid.UUID
    address: str
    title: str
    price_minor: int
    status: str
    created_at: datetime


class AdminPacksOut(BaseModel):
    packs_on: bool
    revisions_on: bool
    packs: list[Q.Pack]
    purchases: list[PurchaseRow] = []


async def _admin(db: AsyncSession) -> AdminPacksOut:
    from app.models import RepairObject

    cfg = await Q.load(db)
    rows = (
        await db.execute(
            select(DesignPack, RepairObject.address_text)
            .join(RepairObject, RepairObject.id == DesignPack.object_id)
            .where(DesignPack.status != "pending")
            .order_by(DesignPack.created_at.desc())
            .limit(50)
        )
    ).all()
    return AdminPacksOut(
        packs_on=cfg.packs_on,
        revisions_on=cfg.revisions_on,
        packs=cfg.packs,
        purchases=[
            PurchaseRow(
                id=x.id,
                object_id=x.object_id,
                address=addr,
                title=x.title,
                price_minor=x.price_minor,
                status=x.status,
                created_at=x.created_at,
            )
            for x, addr in rows
        ],
    )


@router.get("/admin/design/packs", response_model=AdminPacksOut, summary="Пакеты дизайна")
async def get_admin_packs(current: PlatformAdmin, db: DbSession) -> AdminPacksOut:
    return await _admin(db)


class AdminPacksIn(BaseModel):
    packs_on: bool | None = None
    revisions_on: bool | None = None
    packs: list[Q.Pack] | None = Field(default=None, max_length=10)


@router.put("/admin/design/packs", response_model=AdminPacksOut, summary="Изменить пакеты")
async def put_admin_packs(
    body: AdminPacksIn, current: PlatformAdmin, request: Request, db: DbSession
) -> AdminPacksOut:
    old = await Q.load(db)
    update: dict[str, Any] = {}
    if body.packs_on is not None:
        update["packs_on"] = body.packs_on
    if body.revisions_on is not None:
        update["revisions_on"] = body.revisions_on
    if body.packs is not None:
        keys = [x.key for x in body.packs]
        if len(set(keys)) != len(keys):
            raise Problem(422, "validation-error", "У пакетов должны быть разные коды")
        update["packs"] = body.packs
    cfg = await Q.save(db, old.model_copy(update=update))
    audit(
        db,
        entity_type="site_setting",
        entity_id=None,
        action="design.packs_changed",
        actor_id=current.id,
        ip=client_ip(request),
        old={k: v for k, v in old.model_dump().items() if k in update},
        new={k: v for k, v in cfg.model_dump().items() if k in update},
    )
    await db.commit()
    return await _admin(db)


# ---------- для Миры ----------


async def mira_lines(db: AsyncSession, obj: Any, p: DesignProject | None) -> str:
    """Что Мира знает о лимитах, правках и пакетах дизайна — чтобы подсказывать клиенту,
    когда правки или картинки заканчиваются. Пусто, если всё выключено."""
    if obj.soul:
        return ""
    cfg, tariff, limits, used = await Q.for_object(db, obj, p)
    lines: list[str] = []
    if cfg.on:
        left = Q.left(limits, used)
        lines.append(
            f"Дизайн по тарифу «{Q.TITLES[tariff]}» с купленными пакетами: вариантов осталось "
            f"{left.variants} из {limits.variants}, картинок {left.images} из {limits.images}, "
            f"правок {left.revisions} из {limits.revisions}."
        )
    if cfg.revisions_on:
        if p is not None and p.finalized_at is not None:
            lines.append(
                "Клиент утвердил дизайн: вариант зафиксирован. Поменять — кнопка «Вернуть на "
                "доработку» на странице дизайна."
            )
        else:
            lines.append(
                "Правки: если клиенту что-то не нравится на картинке, подскажи блок «Правки через "
                "Миру» на странице дизайна — там пишут своими словами, что поменять, и нейросеть "
                "перерисует нарисованный вариант с учётом прежних правок. Когда вариант нравится — "
                "кнопка «Утвердить дизайн»."
            )
    offers = [x for x in cfg.packs if x.on] if cfg.packs_on else []
    if offers:
        # Цен пакетов не даём: каждая лишняя сумма ослабляет проверку «Мира не выдумывает цены».
        # Клиент видит цены в блоке «Пакеты дизайна».
        lines.append(
            "Если вариантов, картинок или правок не хватает — пакеты дизайна в блоке «Пакеты "
            "дизайна» на странице дизайна (цены там же): "
            + "; ".join(
                f"«{x.title}» (+{x.variants} вар., +{x.images} карт., +{x.revisions} правок"
                + (f", +{x.videos} видео" if x.videos else "")
                + ")"
                for x in offers
            )
            + "."
        )
    return "\n".join(lines)
