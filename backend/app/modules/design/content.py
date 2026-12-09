"""Лимиты дизайна по тарифу (клиенту и на сайте) и библиотека контента для наших роликов.

Библиотека — картинки и ролики по дизайну, которые клиент не принял: поменял отделку или
стиль, и они остались в прежней версии проекта. Берём их только если заказчик объекта дал
отдельное согласие ``design_content`` (галочка на странице дизайна, текст —
/legal/content-consent). Не берём «Ремонт с душой» (там работает живой дизайнер).

Что уходит в библиотеку: сама картинка (нейросеть рисует её по описанию отделки — без людей,
надписей, плана и адреса), стиль и тип комнаты. Имени, телефона, адреса, плана, названий
комнат, сумм — нет. Ролик по дизайну — ссылка на ролик завода. Каждый материал администратор
смотрит сам и отмечает «Подходит» или «Убрать»; в ролики и выгрузку идёт только «Подходит».

Отзыв согласия: всё, что ещё не использовано, помечается «Согласие отозвано» и больше не
выдаётся.
"""

import io
import json
import uuid
import zipfile
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Query, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.access import load_object
from app.core.audit import audit
from app.core.config import get_settings
from app.core.deps import Auth, DbSession, PlatformAdmin, client_ip
from app.core.ids import uuid7
from app.core.problems import Problem
from app.core.security import utcnow
from app.core.storage import get_storage, signed_file_url
from app.models import (
    Consent,
    ContentItem,
    DesignPack,
    DesignProject,
    DesignRender,
    DesignVideo,
    PromoVideo,
    RepairObject,
)
from app.models.enums import ConsentType
from app.modules.auth import service as auth_service
from app.modules.design import quota as Q
from app.modules.factory import client as factory
from app.modules.factory import settings as factory_settings

router = APIRouter(tags=["design"])

# Версия текста /legal/content-consent. Меняете текст — меняете версию и там, и здесь.
CONTENT_CONSENT_VERSION = "2026-12-v1"
# Ссылки на кадры для завода живут 12 часов: ролик может ждать в очереди.
FACTORY_TTL_S = 12 * 3600
MAX_EXPORT = 100
MAX_FACTORY_IMAGES = 4


# ---------- что входит в тариф ----------


class PublicTariff(BaseModel):
    code: str
    title: str
    variants: int
    images: int
    videos: int
    revisions: int = 0


class PublicQuotas(BaseModel):
    on: bool
    tariffs: list[PublicTariff]
    # Пакеты дизайна, которые можно докупить (выключены — пусто).
    packs: list[Q.PackOut] = []
    revisions_on: bool = False


@router.get("/design/quotas", response_model=PublicQuotas, summary="Дизайн по тарифам (сайт)")
async def public_quotas(db: DbSession) -> PublicQuotas:
    cfg = await Q.load(db)
    return PublicQuotas(
        on=cfg.on,
        tariffs=[
            PublicTariff(code=k, title=Q.TITLES[k], **cfg.tariffs[k].model_dump())
            for k in Q.TARIFF_KEYS
        ],
        packs=_packs(cfg),
        revisions_on=cfg.revisions_on,
    )


def _packs(cfg: Q.QuotaConfig) -> list[Q.PackOut]:
    if not cfg.packs_on:
        return []
    return [Q.PackOut(**p.model_dump(exclude={"on"})) for p in cfg.packs if p.on]


async def _quota_out(
    db: AsyncSession, obj: RepairObject, user_id: uuid.UUID, is_customer: bool
) -> Q.QuotaOut:
    p = (
        await db.execute(select(DesignProject).where(DesignProject.object_id == obj.id))
    ).scalar_one_or_none()
    cfg, tariff, limits, used = await Q.for_object(db, obj, p)
    can = cfg.library_on and is_customer and not obj.soul
    bought = (
        (
            await db.execute(
                select(DesignPack)
                .where(DesignPack.object_id == obj.id, DesignPack.status.in_(("paid", "refunded")))
                .order_by(DesignPack.created_at)
            )
        )
        .scalars()
        .all()
    )
    return Q.QuotaOut(
        on=cfg.on,
        tariff=tariff,
        tariff_title=Q.TITLES[tariff],
        limits=limits,
        extra=await Q.bought_limits(db, obj.id),
        used=used,
        left=Q.left(limits, used),
        # «Ремонт с душой» ведёт дизайнер-человек: ни пакетов, ни правок через Миру.
        packs_on=cfg.packs_on and not obj.soul,
        packs=[] if obj.soul else _packs(cfg),
        bought=[
            Q.BoughtOut(
                id=b.id,
                title=b.title,
                status=b.status,
                price_minor=b.price_minor,
                created_at=b.created_at,
            )
            for b in bought
        ],
        revisions_on=cfg.revisions_on and not obj.soul,
        finalized_at=p.finalized_at if p else None,
        library_on=cfg.library_on,
        can_consent=can,
        consent=can
        and await auth_service.has_active_consent(db, user_id, ConsentType.design_content),
    )


@router.get(
    "/objects/{object_id}/design/quota",
    response_model=Q.QuotaOut,
    summary="Что входит в тариф по дизайну и сколько осталось",
)
async def object_quota(object_id: uuid.UUID, current: Auth, db: DbSession) -> Q.QuotaOut:
    access = await load_object(db, current, object_id)
    return await _quota_out(db, access.obj, current.id, access.is_customer)


class ConsentIn(BaseModel):
    agree: bool


@router.put(
    "/objects/{object_id}/design/content-consent",
    response_model=Q.QuotaOut,
    summary="Согласие на непринятые варианты в наших роликах",
)
async def put_consent(
    object_id: uuid.UUID, body: ConsentIn, current: Auth, request: Request, db: DbSession
) -> Q.QuotaOut:
    access = await load_object(db, current, object_id)
    if not access.is_customer:
        raise Problem(403, "forbidden", "Согласие даёт заказчик")
    ip = client_ip(request)
    has = await auth_service.has_active_consent(db, current.id, ConsentType.design_content)
    if body.agree and not has:
        auth_service.grant_consent(
            db, current.id, ConsentType.design_content, ip, version=CONTENT_CONSENT_VERSION
        )
    elif not body.agree and has:
        await revoke(db, current.id, ip)
    await db.commit()
    return await _quota_out(db, access.obj, current.id, access.is_customer)


async def revoke(db: AsyncSession, user_id: uuid.UUID, ip: str | None) -> None:
    """Отзыв: согласие закрываем, а неиспользованные материалы клиента убираем из библиотеки."""
    now = utcnow()
    await db.execute(
        update(Consent)
        .where(
            Consent.user_id == user_id,
            Consent.type == ConsentType.design_content,
            Consent.revoked_at.is_(None),
        )
        .values(revoked_at=now)
    )
    await withdraw(db, user_id)
    audit(
        db,
        entity_type="consent",
        entity_id=user_id,
        action=f"consent.revoked.{ConsentType.design_content}",
        actor_id=user_id,
        ip=ip,
    )


async def withdraw(db: AsyncSession, user_id: uuid.UUID) -> None:
    objects = select(RepairObject.id).where(RepairObject.customer_id == user_id)
    await db.execute(
        update(ContentItem)
        .where(ContentItem.object_id.in_(objects), ContentItem.status.in_(("new", "ok")))
        .values(status="withdrawn")
    )


# ---------- сбор библиотеки ----------


async def _consents(db: AsyncSession) -> dict[uuid.UUID, Consent]:
    rows = (
        await db.execute(
            select(Consent)
            .where(Consent.type == ConsentType.design_content, Consent.revoked_at.is_(None))
            .order_by(Consent.granted_at)
        )
    ).scalars()
    return {c.user_id: c for c in rows}


def _room_type(prompt: str) -> str | None:
    try:
        value = json.loads(prompt).get("room_type")
    except (ValueError, AttributeError):
        return None
    return str(value)[:30] if value else None


async def collect(db: AsyncSession) -> int:
    """Добавляет в библиотеку новые непринятые картинки и ролики клиентов с согласием и
    убирает материалы тех, кто согласие отозвал. Возвращает, сколько добавлено."""
    consents = await _consents(db)
    # Отозвали согласие (или его не было) — неиспользованное больше не выдаём.
    stale = (
        await db.execute(
            select(ContentItem.id, RepairObject.customer_id)
            .join(RepairObject, RepairObject.id == ContentItem.object_id)
            .where(ContentItem.status.in_(("new", "ok")))
        )
    ).all()
    gone = [i for i, customer in stale if customer not in consents]
    if gone:
        await db.execute(
            update(ContentItem).where(ContentItem.id.in_(gone)).values(status="withdrawn")
        )
    if not (await Q.load(db)).library_on or not consents:
        await db.flush()
        return 0
    added = 0
    base = (
        RepairObject.customer_id.in_(list(consents)),
        RepairObject.soul.is_(False),
        RepairObject.deleted_at.is_(None),
    )
    renders = (
        await db.execute(
            select(DesignRender, DesignProject, RepairObject)
            .join(DesignProject, DesignProject.id == DesignRender.project_id)
            .join(RepairObject, RepairObject.id == DesignProject.object_id)
            .outerjoin(ContentItem, ContentItem.render_id == DesignRender.id)
            .where(
                *base,
                ContentItem.id.is_(None),
                DesignRender.status == "done",
                DesignRender.storage_key.is_not(None),
                # Непринятая: клиент поменял отделку или стиль после этой картинки.
                DesignRender.version < DesignProject.version,
            )
        )
    ).all()
    for r, p, obj in renders:
        c = consents[obj.customer_id]
        db.add(
            ContentItem(
                id=uuid7(),
                kind="image",
                render_id=r.id,
                object_id=obj.id,
                style=r.style or p.style,
                room_type=_room_type(r.prompt),
                storage_key=r.storage_key,
                status="new",
                consent_version=c.text_version,
                consent_at=c.granted_at,
            )
        )
        added += 1
    videos = (
        await db.execute(
            select(DesignVideo, DesignProject, RepairObject)
            .join(DesignProject, DesignProject.id == DesignVideo.project_id)
            .join(RepairObject, RepairObject.id == DesignProject.object_id)
            .outerjoin(ContentItem, ContentItem.video_id == DesignVideo.id)
            .where(
                *base,
                ContentItem.id.is_(None),
                DesignVideo.status == "done",
                DesignVideo.url.is_not(None),
                DesignVideo.version < DesignProject.version,
            )
        )
    ).all()
    for v, p, obj in videos:
        c = consents[obj.customer_id]
        db.add(
            ContentItem(
                id=uuid7(),
                kind="video",
                video_id=v.id,
                object_id=obj.id,
                style=v.style or p.style,
                url=v.url,
                status="new",
                consent_version=c.text_version,
                consent_at=c.granted_at,
            )
        )
        added += 1
    await db.flush()
    return added


# ---------- админка ----------


class AdminQuotaOut(BaseModel):
    on: bool
    library_on: bool
    tariffs: list[PublicTariff]


def _admin_out(cfg: Q.QuotaConfig) -> AdminQuotaOut:
    return AdminQuotaOut(
        on=cfg.on,
        library_on=cfg.library_on,
        tariffs=[
            PublicTariff(code=k, title=Q.TITLES[k], **cfg.tariffs[k].model_dump())
            for k in Q.TARIFF_KEYS
        ],
    )


@router.get("/admin/design/quota", response_model=AdminQuotaOut, summary="Лимиты дизайна")
async def get_admin_quota(current: PlatformAdmin, db: DbSession) -> AdminQuotaOut:
    return _admin_out(await Q.load(db))


class AdminQuotaIn(BaseModel):
    on: bool
    library_on: bool
    tariffs: dict[str, Q.Limits]


@router.put("/admin/design/quota", response_model=AdminQuotaOut, summary="Изменить лимиты")
async def put_admin_quota(
    body: AdminQuotaIn, current: PlatformAdmin, request: Request, db: DbSession
) -> AdminQuotaOut:
    unknown = set(body.tariffs) - set(Q.TARIFF_KEYS)
    if unknown:
        raise Problem(422, "bad-tariff", f"Неизвестный тариф: {', '.join(sorted(unknown))}")
    old = await Q.load(db)
    cfg = await Q.save(
        db,
        Q.QuotaConfig(
            on=body.on,
            library_on=body.library_on,
            # Чего не прислали (например, правок из старой админки) — оставляем как было.
            tariffs={
                **old.tariffs,
                **{
                    k: old.tariffs[k].model_copy(update=v.model_dump(exclude_unset=True))
                    for k, v in body.tariffs.items()
                },
            },
        ),
    )
    audit(
        db,
        entity_type="site_setting",
        entity_id=None,
        action="design.quota_changed",
        actor_id=current.id,
        ip=client_ip(request),
        old=old.model_dump(),
        new=cfg.model_dump(),
    )
    await db.commit()
    return _admin_out(cfg)


Status = Literal["new", "ok", "excluded", "withdrawn", "used"]


class ItemOut(BaseModel):
    id: uuid.UUID
    kind: str
    style: str | None
    room_type: str | None
    status: str
    url: str | None
    created_at: datetime
    consent_version: str
    consent_at: datetime
    used_at: datetime | None
    used_in: str | None


class LibraryOut(BaseModel):
    library_on: bool
    counts: dict[str, int]
    items: list[ItemOut]
    added: int = 0


def _item_out(i: ContentItem, viewer: uuid.UUID) -> ItemOut:
    url = signed_file_url("content", i.id, viewer) if i.storage_key else i.url
    return ItemOut(
        id=i.id,
        kind=i.kind,
        style=i.style,
        room_type=i.room_type,
        status=i.status,
        url=url if i.status != "withdrawn" else None,
        created_at=i.created_at,
        consent_version=i.consent_version,
        consent_at=i.consent_at,
        used_at=i.used_at,
        used_in=i.used_in,
    )


async def _library(
    db: AsyncSession, viewer: uuid.UUID, status: str | None, added: int = 0
) -> LibraryOut:
    rows = await db.execute(
        select(ContentItem.status, func.count(ContentItem.id)).group_by(ContentItem.status)
    )
    counts = {str(k): int(n) for k, n in rows.all()}
    q = select(ContentItem).order_by(ContentItem.created_at.desc()).limit(300)
    if status:
        q = q.where(ContentItem.status == status)
    items = (await db.execute(q)).scalars().all()
    return LibraryOut(
        library_on=(await Q.load(db)).library_on,
        counts={k: int(counts.get(k, 0)) for k in ("new", "ok", "excluded", "withdrawn", "used")},
        items=[_item_out(i, viewer) for i in items],
        added=added,
    )


@router.get("/admin/content", response_model=LibraryOut, summary="Библиотека контента")
async def get_library(
    current: PlatformAdmin, db: DbSession, status: Status | None = None
) -> LibraryOut:
    added = await collect(db)
    await db.commit()
    return await _library(db, current.id, status, added)


class MarkIn(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1, max_length=300)
    status: Literal["new", "ok", "excluded"]


@router.put("/admin/content", response_model=LibraryOut, summary="Отметить: подходит / убрать")
async def mark(body: MarkIn, current: PlatformAdmin, request: Request, db: DbSession) -> LibraryOut:
    await collect(db)  # сначала уберём то, по чему отозвано согласие
    await db.execute(
        update(ContentItem)
        .where(ContentItem.id.in_(body.ids), ContentItem.status.in_(("new", "ok", "excluded")))
        .values(status=body.status)
    )
    audit(
        db,
        entity_type="content_item",
        entity_id=None,
        action=f"content.marked_{body.status}",
        actor_id=current.id,
        ip=client_ip(request),
        new={"ids": [str(i) for i in body.ids]},
    )
    await db.commit()
    return await _library(db, current.id, None)


async def _ready(db: AsyncSession, ids: list[uuid.UUID]) -> list[ContentItem]:
    """Только отмеченные «Подходит» (или уже использованные) и с действующим согласием."""
    await collect(db)
    q = select(ContentItem).where(ContentItem.status.in_(("ok", "used")))
    if ids:
        q = q.where(ContentItem.id.in_(ids))
    else:
        q = q.where(ContentItem.status == "ok")
    return list((await db.execute(q.order_by(ContentItem.created_at).limit(MAX_EXPORT))).scalars())


def _mark_used(items: list[ContentItem], where: str) -> None:
    now = utcnow()
    for i in items:
        i.status, i.used_at, i.used_in = "used", now, where[:100]


@router.get(
    "/admin/content/export",
    summary="Скачать подходящие материалы (ZIP: картинки + manifest.json)",
    response_class=Response,
)
async def export_zip(
    current: PlatformAdmin,
    request: Request,
    db: DbSession,
    ids: list[uuid.UUID] = Query(default=[]),  # noqa: B008
) -> Response:
    items = await _ready(db, ids)
    if not items:
        raise Problem(404, "nothing", "Нет материалов с отметкой «Подходит»")
    buf = io.BytesIO()
    manifest = []
    storage = get_storage()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for n, i in enumerate(items, 1):
            entry = {"n": n, "kind": i.kind, "style": i.style, "room_type": i.room_type}
            if i.kind == "image" and i.storage_key:
                name = f"{n:03d}_{i.style or 'style'}_{i.room_type or 'room'}.jpg"
                z.writestr(name, await storage.get(i.storage_key))
                entry["file"] = name
            else:
                entry["url"] = i.url
            manifest.append(entry)
        z.writestr(
            "manifest.json",
            json.dumps(
                {
                    "source": "moonra: непринятые варианты дизайна, с согласия клиентов",
                    "note": "Без данных клиентов: только стиль и тип комнаты.",
                    "items": manifest,
                },
                ensure_ascii=False,
                indent=2,
            ),
        )
    day = utcnow().strftime("%Y-%m-%d")
    _mark_used(items, f"zip {day}")
    audit(
        db,
        entity_type="content_item",
        entity_id=None,
        action="content.exported",
        actor_id=current.id,
        ip=client_ip(request),
        new={"ids": [str(i.id) for i in items]},
    )
    await db.commit()
    return Response(
        buf.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="moonra-content-{day}.zip"'},
    )


class FactoryIn(BaseModel):
    ids: list[uuid.UUID] = Field(min_length=1, max_length=MAX_FACTORY_IMAGES)
    lang: Literal["ru", "en"] = "ru"
    voice: bool = True
    orientation: Literal["vertical", "horizontal"] = "vertical"
    idea: str | None = Field(default=None, max_length=1000)


class FactoryOut(BaseModel):
    promo_id: uuid.UUID
    library: LibraryOut


@router.post(
    "/admin/content/factory",
    response_model=FactoryOut,
    summary="Сделать ролик в контент-заводе из кадров библиотеки",
)
async def to_factory(
    body: FactoryIn, current: PlatformAdmin, request: Request, db: DbSession
) -> FactoryOut:
    conn = await factory_settings.load(db)
    if not conn or not conn.key:
        raise Problem(409, "factory-off", "Контент-завод не подключён")
    items = [i for i in await _ready(db, body.ids) if i.kind == "image" and i.storage_key]
    if not items:
        raise Problem(422, "no-images", "Выберите картинки с отметкой «Подходит»")
    base = get_settings().public_base_url.rstrip("/")
    images = []
    for i in items:
        url = base + signed_file_url("content", i.id, current.id, ttl_s=FACTORY_TTL_S)
        if url.startswith("https://"):
            images.append({"url": url, "room_type": i.room_type or "living"})
    if not images:
        raise Problem(409, "no-https", "У сайта нет адреса https — завод не сможет забрать кадры")
    styles = [i.style for i in items if i.style]
    # Тот же формат, что и ролик по дизайну клиента (kind=design): завод его уже умеет.
    brief = {
        "kind": "design",
        "project_id": "library",
        "style": max(set(styles), key=styles.count) if styles else "minimal",
        "rooms": [{"room_type": x["room_type"]} for x in images],
        "images": images,
        "lang": body.lang,
        "voice": body.voice,
        "orientation": body.orientation,
        "idea": body.idea,
        "brand": await factory_settings.brand(db),
    }
    try:
        job = await factory.order(conn, brief)
    except Exception:  # noqa: BLE001
        raise Problem(502, "factory-failed", "Контент-завод не ответил, попробуйте позже") from None
    v = PromoVideo(
        audience="clients",
        lang=body.lang,
        idea=(body.idea or "") + f" [из библиотеки дизайна: {len(images)} кадр.]",
        voice=body.voice,
        orientation=body.orientation,
        job_id=job,
        status="processing",
        requested_at=utcnow(),
        created_by=current.id,
    )
    db.add(v)
    await db.flush()
    _mark_used(items, f"factory {v.id}")
    audit(
        db,
        entity_type="promo_video",
        entity_id=v.id,
        action="content.to_factory",
        actor_id=current.id,
        ip=client_ip(request),
        new={"ids": [str(i.id) for i in items]},
    )
    await db.commit()
    return FactoryOut(promo_id=v.id, library=await _library(db, current.id, None))
