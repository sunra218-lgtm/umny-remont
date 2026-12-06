"""Маркетплейс исполнителей — второй режим поиска подрядчика рядом с подбором платформой.

* Каталог: проверенные компании, бригады, мастера, архитекторы, инженеры и смежные
  специалисты с профилем, портфолио выполненных работ и оценками; плюс дизайнеры интерьера.
* Заказчик выбирает режим на объекте: «подберёт платформа» или «выберу сам из откликов».
* В режиме маркетплейса заказчик публикует заявку (без точного адреса), подрядчики
  откликаются с ценой, сроком и датой начала, заказчик выбирает отклик — подрядчик
  назначается на объект так же, как при подборе платформой.
* Кроме ремонта целиком заказчик размещает заказы на дизайн-проект, архитектурный и инженерный
  проект и отдельные работы — откликаются те, кто такие заказы берёт.
* После завершения объекта, замены подрядчика или сданного заказа заказчик ставит оценку —
  из неё складывается рейтинг.
"""

import asyncio
import uuid
from datetime import date, datetime
from typing import Literal

from fastapi import APIRouter, File, Form, Query, Request, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import array as pg_array

from app.core.access import load_object
from app.core.audit import audit
from app.core.config import get_settings
from app.core.deps import Auth, CurrentUser, DbSession, client_ip
from app.core.ids import uuid7
from app.core.problems import Problem
from app.core.security import utcnow
from app.core.storage import get_storage, signed_file_url
from app.domain.design import STYLES
from app.domain.market import (
    BIDDER_KINDS,
    DEFAULT_KIND,
    ORDER_CATEGORIES,
    WORK_TYPES,
    can_bid,
)
from app.models import (
    ContractorChange,
    ContractorProfile,
    ContractorReview,
    DesignerContract,
    DesignerPhoto,
    DesignerProfile,
    DesignProject,
    MarketBid,
    MarketTask,
    Organization,
    OrgMember,
    PortfolioPhoto,
    PortfolioWork,
    RepairObject,
    User,
)
from app.models.enums import ObjectStatus, OrgRole, OrgType
from app.modules.field.antifraud import NotAnImage, inspect_image
from app.modules.market.service import can_choose_contractor, contractor_assigned
from app.modules.notifications import service as notes
from app.modules.soul.router import start_funding

router = APIRouter(tags=["market"])

MODES = ("platform", "market")
KindName = Literal["company", "brigade", "master", "architect", "engineer", "specialist"]
Category = Literal["repair", "works", "design", "architecture", "engineering"]
STYLE_TITLES = {st["key"]: st["title"] for st in STYLES}
# Заказ можно разместить, пока объект не завершён и не отменён.
CLOSED_OBJECT = (ObjectStatus.completed, ObjectStatus.cancelled)
DESIGNER_ACTIVE = ("invited", "offered", "funding", "working", "submitted")
BIDDER_ROLES = {OrgRole.contractor_admin, OrgRole.estimator}
MAX_PORTFOLIO = 30


def _verified_contractors(current: CurrentUser, roles: set[OrgRole]) -> list[Organization]:
    return [
        org
        for member, org in current.memberships
        if org.type == OrgType.contractor
        and org.verified_at is not None
        and org.deleted_at is None
        and member.role in roles
    ]


async def _contractor(db: DbSession, org_id: uuid.UUID) -> Organization:
    org = await db.get(Organization, org_id)
    if org is None or org.deleted_at is not None or org.type != OrgType.contractor:
        raise Problem(404, "not-found", "Подрядчик не найден")
    return org


# ---------- каталог и профиль ----------


class ContractorCard(BaseModel):
    org_id: uuid.UUID
    name: str
    legal_name: str
    kind: str
    city: str | None
    specializations: list[str]
    team_size: int | None
    since_year: int | None
    verified: bool
    accepts_tasks: bool
    rating: float | None
    reviews: int
    objects_done: int
    objects_in_work: int
    cover_url: str | None
    vip: bool = False
    works_count: int = 0
    price_m2_kop: int | None = None


class PortfolioOut(BaseModel):
    id: uuid.UUID
    url: str
    caption: str | None


class WorkOut(BaseModel):
    id: uuid.UUID
    title: str
    description: str | None
    city: str | None
    area_m2: float | None
    days: int | None
    budget_kop: int | None
    year: int | None
    work_types: list[str]
    # Сделано через платформу: срок и бюджет подтверждены объектом.
    on_platform: bool
    photos: list[PortfolioOut]


class ReviewOut(BaseModel):
    rating: int
    text: str | None
    created_at: datetime
    org_id: uuid.UUID | None = None


class ContractorOut(ContractorCard):
    about: str | None
    # Общие фото, не привязанные к работе.
    portfolio: list[PortfolioOut]
    works: list[WorkOut] = []
    review_list: list[ReviewOut]
    can_edit: bool


async def _stats(
    db: DbSession, org_ids: list[uuid.UUID]
) -> tuple[dict[uuid.UUID, tuple[float, int]], dict[uuid.UUID, tuple[int, int]]]:
    if not org_ids:
        return {}, {}
    ratings = {
        o: (float(avg), n)
        for o, avg, n in (
            await db.execute(
                select(
                    ContractorReview.org_id,
                    func.avg(ContractorReview.rating),
                    func.count(),
                )
                .where(ContractorReview.org_id.in_(org_ids))
                .group_by(ContractorReview.org_id)
            )
        ).all()
    }
    done = func.count().filter(RepairObject.status == ObjectStatus.completed)
    work = func.count().filter(RepairObject.status.in_([ObjectStatus.active, ObjectStatus.dispute]))
    objects = {
        o: (d, w)
        for o, d, w in (
            await db.execute(
                select(RepairObject.contractor_org_id, done, work)
                .where(
                    RepairObject.contractor_org_id.in_(org_ids),
                    RepairObject.deleted_at.is_(None),
                )
                .group_by(RepairObject.contractor_org_id)
            )
        ).all()
    }
    return ratings, objects


async def _cards(
    db: DbSession, orgs: list[Organization], viewer: uuid.UUID
) -> list[ContractorCard]:
    ids = [o.id for o in orgs]
    if not ids:
        return []
    profiles = {
        p.org_id: p
        for p in (
            await db.execute(select(ContractorProfile).where(ContractorProfile.org_id.in_(ids)))
        ).scalars()
    }
    covers: dict[uuid.UUID, uuid.UUID] = {}
    for org_id, photo_id in (
        await db.execute(
            select(PortfolioPhoto.org_id, PortfolioPhoto.id)
            .where(PortfolioPhoto.org_id.in_(ids))
            .order_by(PortfolioPhoto.created_at)
        )
    ).all():
        covers.setdefault(org_id, photo_id)
    works = dict(
        (
            await db.execute(
                select(PortfolioWork.org_id, func.count())
                .where(PortfolioWork.org_id.in_(ids))
                .group_by(PortfolioWork.org_id)
            )
        ).all()
    )
    ratings, objects = await _stats(db, ids)
    out = []
    for org in orgs:
        p = profiles.get(org.id)
        r = ratings.get(org.id)
        d, w = objects.get(org.id, (0, 0))
        cover = covers.get(org.id)
        out.append(
            ContractorCard(
                org_id=org.id,
                name=(p.display_name if p else None) or org.legal_name,
                legal_name=org.legal_name,
                kind=p.kind if p else DEFAULT_KIND,
                city=p.city if p else None,
                specializations=p.specializations if p else [],
                team_size=p.team_size if p else None,
                since_year=p.since_year if p else None,
                verified=org.verified_at is not None,
                accepts_tasks=p.accepts_tasks if p else True,
                rating=round(r[0], 2) if r else None,
                reviews=r[1] if r else 0,
                objects_done=d,
                objects_in_work=w,
                cover_url=signed_file_url("portfolio", cover, viewer) if cover else None,
                vip=org.vip_at is not None,
                works_count=works.get(org.id, 0),
                price_m2_kop=p.price_m2_kop if p else None,
            )
        )
    return out


def _catalog_stmt(kind: str | None, work_type: str | None, q: str | None, vip: bool):  # type: ignore[no-untyped-def]
    stmt = (
        select(Organization)
        .outerjoin(ContractorProfile, ContractorProfile.org_id == Organization.id)
        .where(
            Organization.type == OrgType.contractor,
            Organization.deleted_at.is_(None),
            Organization.verified_at.is_not(None),
        )
        .order_by(Organization.legal_name)
        .limit(200)
    )
    if work_type:
        stmt = stmt.where(ContractorProfile.specializations.contains([work_type]))
    if kind == DEFAULT_KIND:
        stmt = stmt.where((ContractorProfile.kind == kind) | ContractorProfile.id.is_(None))
    elif kind:
        stmt = stmt.where(ContractorProfile.kind == kind)
    if vip:
        stmt = stmt.where(Organization.vip_at.is_not(None))
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            Organization.legal_name.ilike(like)
            | ContractorProfile.display_name.ilike(like)
            | ContractorProfile.city.ilike(like)
        )
    return stmt


def _sort_cards(cards: list[ContractorCard]) -> list[ContractorCard]:
    # Сначала VIP, потом с оценками и опытом на платформе, потом с портфолио.
    cards.sort(key=lambda c: (not c.vip, -(c.rating or 0), -c.objects_done, -c.works_count, c.name))
    return cards


@router.get("/contractors", response_model=list[ContractorCard], summary="Каталог подрядчиков")
async def catalog(
    current: Auth,
    db: DbSession,
    work_type: str | None = None,
    kind: KindName | None = None,
    q: str | None = Query(default=None, max_length=100),
    vip: bool = False,
) -> list[ContractorCard]:
    orgs = list((await db.execute(_catalog_stmt(kind, work_type, q, vip))).scalars())
    return _sort_cards(await _cards(db, orgs, current.id))


class SpecialistCard(BaseModel):
    """Строка общего каталога: организация-исполнитель или дизайнер интерьера."""

    category: str
    id: uuid.UUID
    name: str
    city: str | None
    tags: list[str]
    rating: float | None
    reviews: int
    done: int
    works_count: int
    cover_url: str | None
    vip: bool
    accepts: bool
    since_year: int | None
    price_m2_kop: int | None = None


@router.get(
    "/market/specialists",
    response_model=list[SpecialistCard],
    summary="Все исполнители: компании, бригады, мастера, дизайнеры, архитекторы, инженеры",
)
async def specialists(
    current: Auth,
    db: DbSession,
    category: Literal[
        "company", "brigade", "master", "architect", "engineer", "specialist", "designer"
    ]
    | None = None,
    work_type: str | None = None,
    q: str | None = Query(default=None, max_length=100),
) -> list[SpecialistCard]:
    out: list[SpecialistCard] = []
    if category != "designer":
        orgs = list((await db.execute(_catalog_stmt(category, work_type, q, False))).scalars())
        for c in _sort_cards(await _cards(db, orgs, current.id)):
            out.append(
                SpecialistCard(
                    category=c.kind,
                    id=c.org_id,
                    name=c.name,
                    city=c.city,
                    tags=[WORK_TYPES.get(t, t) for t in c.specializations],
                    rating=c.rating,
                    reviews=c.reviews,
                    done=c.objects_done,
                    works_count=c.works_count,
                    cover_url=c.cover_url,
                    vip=c.vip,
                    accepts=c.accepts_tasks,
                    since_year=c.since_year,
                    price_m2_kop=c.price_m2_kop,
                )
            )
    if category in (None, "designer") and not work_type:
        stmt = (
            select(DesignerProfile)
            .where(DesignerProfile.verified_at.is_not(None))
            .order_by(DesignerProfile.display_name)
            .limit(200)
        )
        if q:
            like = f"%{q.strip()}%"
            stmt = stmt.where(
                DesignerProfile.display_name.ilike(like) | DesignerProfile.city.ilike(like)
            )
        profiles = list((await db.execute(stmt)).scalars())
        users = [p.user_id for p in profiles]
        done = (
            dict(
                (
                    await db.execute(
                        select(DesignerContract.designer_id, func.count())
                        .where(
                            DesignerContract.designer_id.in_(users),
                            DesignerContract.status == "approved",
                        )
                        .group_by(DesignerContract.designer_id)
                    )
                ).all()
            )
            if users
            else {}
        )
        covers: dict[uuid.UUID, uuid.UUID] = {}
        photos: dict[uuid.UUID, int] = {}
        if profiles:
            for pid, photo_id in (
                await db.execute(
                    select(DesignerPhoto.profile_id, DesignerPhoto.id)
                    .where(DesignerPhoto.profile_id.in_([p.id for p in profiles]))
                    .order_by(DesignerPhoto.created_at)
                )
            ).all():
                covers.setdefault(pid, photo_id)
                photos[pid] = photos.get(pid, 0) + 1
        for p in profiles:
            cover = covers.get(p.id)
            out.append(
                SpecialistCard(
                    category="designer",
                    id=p.user_id,
                    name=p.display_name,
                    city=p.city,
                    tags=[STYLE_TITLES.get(t, t) for t in p.styles],
                    rating=None,
                    reviews=0,
                    done=done.get(p.user_id, 0),
                    works_count=photos.get(p.id, 0),
                    cover_url=signed_file_url("designer", cover, current.id) if cover else None,
                    vip=False,
                    accepts=p.accepts_projects,
                    since_year=p.since_year,
                    price_m2_kop=p.price_m2_kop,
                )
            )
    return out


def _can_edit_profile(current: CurrentUser, org_id: uuid.UUID) -> bool:
    return current.is_platform_admin or OrgRole.contractor_admin in current.roles_in_org(org_id)


def _photo_out(p: PortfolioPhoto, viewer: uuid.UUID) -> PortfolioOut:
    return PortfolioOut(id=p.id, url=signed_file_url("portfolio", p.id, viewer), caption=p.caption)


async def _contractor_out(db: DbSession, org: Organization, current: CurrentUser) -> ContractorOut:
    can_edit = _can_edit_profile(current, org.id)
    if org.verified_at is None and not can_edit:
        raise Problem(404, "not-found", "Подрядчик не найден")
    card = (await _cards(db, [org], current.id))[0]
    profile = (
        await db.execute(select(ContractorProfile).where(ContractorProfile.org_id == org.id))
    ).scalar_one_or_none()
    photos = list(
        (
            await db.execute(
                select(PortfolioPhoto)
                .where(PortfolioPhoto.org_id == org.id)
                .order_by(PortfolioPhoto.created_at)
            )
        ).scalars()
    )
    works = list(
        (
            await db.execute(
                select(PortfolioWork)
                .where(PortfolioWork.org_id == org.id)
                .order_by(PortfolioWork.year.desc().nulls_last(), PortfolioWork.created_at.desc())
            )
        ).scalars()
    )
    reviews = (
        await db.execute(
            select(ContractorReview)
            .where(ContractorReview.org_id == org.id)
            .order_by(ContractorReview.created_at.desc())
            .limit(50)
        )
    ).scalars()
    return ContractorOut(
        **card.model_dump(),
        about=profile.about if profile else None,
        portfolio=[_photo_out(p, current.id) for p in photos if p.work_id is None],
        works=[
            WorkOut(
                id=w.id,
                title=w.title,
                description=w.description,
                city=w.city,
                area_m2=float(w.area_m2) if w.area_m2 is not None else None,
                days=w.days,
                budget_kop=w.budget_kop,
                year=w.year,
                work_types=w.work_types,
                on_platform=w.object_id is not None,
                photos=[_photo_out(p, current.id) for p in photos if p.work_id == w.id],
            )
            for w in works
        ],
        review_list=[
            ReviewOut(rating=r.rating, text=r.text, created_at=r.created_at) for r in reviews
        ],
        can_edit=can_edit,
    )


@router.get("/contractors/{org_id}", response_model=ContractorOut, summary="Профиль подрядчика")
async def contractor(org_id: uuid.UUID, current: Auth, db: DbSession) -> ContractorOut:
    return await _contractor_out(db, await _contractor(db, org_id), current)


def _check_work_types(types: list[str]) -> list[str]:
    unknown = [s for s in types if s not in WORK_TYPES]
    if unknown:
        raise Problem(422, "unknown-work-type", f"Неизвестный вид работ: {unknown[0]}")
    return list(dict.fromkeys(types))


class ProfileIn(BaseModel):
    kind: KindName = "company"
    display_name: str = Field(min_length=2, max_length=200)
    about: str | None = Field(default=None, max_length=4000)
    city: str | None = Field(default=None, max_length=100)
    specializations: list[str] = Field(default_factory=list, max_length=30)
    team_size: int | None = Field(default=None, ge=1, le=1000)
    since_year: int | None = Field(default=None, ge=1950, le=2100)
    # Цена работ за м² «от», копейки: 100 ₽ – 1 млн ₽ за м².
    price_m2_kop: int | None = Field(default=None, ge=10_000, le=100_000_000)
    accepts_tasks: bool = True


@router.put(
    "/contractors/{org_id}/profile", response_model=ContractorOut, summary="Изменить профиль"
)
async def put_profile(
    org_id: uuid.UUID, body: ProfileIn, current: Auth, request: Request, db: DbSession
) -> ContractorOut:
    org = await _contractor(db, org_id)
    if not _can_edit_profile(current, org.id):
        raise Problem(403, "forbidden", "Профиль ведёт руководитель подрядчика")
    specs = _check_work_types(body.specializations)
    profile = (
        await db.execute(select(ContractorProfile).where(ContractorProfile.org_id == org.id))
    ).scalar_one_or_none()
    if profile is None:
        profile = ContractorProfile(org_id=org.id, display_name=body.display_name)
        db.add(profile)
    data = body.model_dump()
    data["specializations"] = specs
    for k, v in data.items():
        setattr(profile, k, v.strip() if isinstance(v, str) else v)
    audit(
        db,
        entity_type="organization",
        entity_id=org.id,
        action="contractor.profile_updated",
        actor_id=current.id,
        ip=client_ip(request),
        new={
            "display_name": body.display_name,
            "kind": body.kind,
            "price_m2_kop": body.price_m2_kop,
        },
    )
    await db.commit()
    return await _contractor_out(db, org, current)


# ---------- портфолио: выполненные работы и фото ----------


class WorkIn(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    city: str | None = Field(default=None, max_length=100)
    area_m2: float | None = Field(default=None, gt=0, le=100_000)
    days: int | None = Field(default=None, ge=1, le=2000)
    budget_kop: int | None = Field(default=None, gt=0, le=10**12)
    year: int | None = Field(default=None, ge=1950, le=2100)
    work_types: list[str] = Field(default_factory=list, max_length=30)
    # Объект платформы, на котором сделана работа: тогда отметка «сделано на платформе».
    object_id: uuid.UUID | None = None


MAX_WORKS = 50


async def _editable(db: DbSession, current: CurrentUser, org_id: uuid.UUID) -> Organization:
    org = await _contractor(db, org_id)
    if not _can_edit_profile(current, org.id):
        raise Problem(403, "forbidden", "Портфолио ведёт руководитель подрядчика")
    return org


async def _apply_work(db: DbSession, org: Organization, w: PortfolioWork, body: WorkIn) -> None:
    if body.object_id is not None:
        obj = await db.get(RepairObject, body.object_id)
        if obj is None or obj.contractor_org_id != org.id or obj.status != ObjectStatus.completed:
            raise Problem(
                422,
                "not-our-object",
                "Отметить можно только завершённый объект этого подрядчика на платформе",
            )
    data = body.model_dump()
    data["work_types"] = _check_work_types(body.work_types)
    for k, v in data.items():
        setattr(w, k, v.strip() if isinstance(v, str) else v)
    for k in ("description", "city"):
        if not getattr(w, k):
            setattr(w, k, None)


@router.post(
    "/contractors/{org_id}/works",
    response_model=ContractorOut,
    status_code=201,
    summary="Добавить работу в портфолио",
)
async def add_work(
    org_id: uuid.UUID, body: WorkIn, current: Auth, request: Request, db: DbSession
) -> ContractorOut:
    org = await _editable(db, current, org_id)
    count = await db.scalar(
        select(func.count()).select_from(PortfolioWork).where(PortfolioWork.org_id == org.id)
    )
    if (count or 0) >= MAX_WORKS:
        raise Problem(409, "portfolio-full", f"В портфолио не больше {MAX_WORKS} работ")
    w = PortfolioWork(id=uuid7(), org_id=org.id, title=body.title)
    await _apply_work(db, org, w, body)
    db.add(w)
    audit(
        db,
        entity_type="organization",
        entity_id=org.id,
        action="contractor.work_added",
        actor_id=current.id,
        ip=client_ip(request),
        new={"title": w.title},
    )
    await db.commit()
    return await _contractor_out(db, org, current)


@router.put(
    "/contractors/{org_id}/works/{work_id}",
    response_model=ContractorOut,
    summary="Изменить работу в портфолио",
)
async def put_work(
    org_id: uuid.UUID, work_id: uuid.UUID, body: WorkIn, current: Auth, db: DbSession
) -> ContractorOut:
    org = await _editable(db, current, org_id)
    w = await db.get(PortfolioWork, work_id)
    if w is None or w.org_id != org.id:
        raise Problem(404, "not-found", "Работа не найдена")
    await _apply_work(db, org, w, body)
    await db.commit()
    return await _contractor_out(db, org, current)


@router.delete(
    "/contractors/{org_id}/works/{work_id}",
    response_model=ContractorOut,
    summary="Убрать работу из портфолио",
)
async def delete_work(
    org_id: uuid.UUID, work_id: uuid.UUID, current: Auth, db: DbSession
) -> ContractorOut:
    org = await _editable(db, current, org_id)
    w = await db.get(PortfolioWork, work_id)
    if w is None or w.org_id != org.id:
        raise Problem(404, "not-found", "Работа не найдена")
    keys = list(
        (
            await db.execute(
                select(PortfolioPhoto.storage_key).where(PortfolioPhoto.work_id == w.id)
            )
        ).scalars()
    )
    await db.delete(w)
    await db.commit()
    for key in keys:
        await get_storage().delete(key)
    return await _contractor_out(db, org, current)


@router.post(
    "/contractors/{org_id}/portfolio",
    response_model=ContractorOut,
    status_code=201,
    summary="Добавить фото в портфолио",
)
async def add_photo(
    org_id: uuid.UUID,
    current: Auth,
    request: Request,
    db: DbSession,
    photo: UploadFile = File(...),
    caption: str | None = Form(default=None, max_length=200),
    work_id: uuid.UUID | None = Form(default=None),
) -> ContractorOut:
    org = await _editable(db, current, org_id)
    if work_id is not None:
        w = await db.get(PortfolioWork, work_id)
        if w is None or w.org_id != org.id:
            raise Problem(404, "not-found", "Работа не найдена")
    count = await db.scalar(
        select(func.count()).select_from(PortfolioPhoto).where(PortfolioPhoto.org_id == org.id)
    )
    limit = MAX_PORTFOLIO * 4
    if (count or 0) >= limit:
        raise Problem(409, "portfolio-full", f"В портфолио не больше {limit} фото")
    if work_id is None:
        general = await db.scalar(
            select(func.count())
            .select_from(PortfolioPhoto)
            .where(PortfolioPhoto.org_id == org.id, PortfolioPhoto.work_id.is_(None))
        )
        if (general or 0) >= MAX_PORTFOLIO:
            raise Problem(409, "portfolio-full", f"В портфолио не больше {MAX_PORTFOLIO} фото")
    s = get_settings()
    data = await photo.read(s.max_photo_bytes + 1)
    if len(data) > s.max_photo_bytes:
        raise Problem(413, "file-too-large", "Фото слишком большое")
    try:
        info = await asyncio.to_thread(inspect_image, data)
    except NotAnImage as exc:
        raise Problem(422, "not-an-image", str(exc)) from None
    pid = uuid7()
    key = f"portfolio/{org.id}/{pid}.{info.ext}"
    await get_storage().put(key, data, info.content_type)
    db.add(
        PortfolioPhoto(
            id=pid,
            org_id=org.id,
            work_id=work_id,
            storage_key=key,
            content_type=info.content_type,
            caption=caption.strip() if caption else None,
        )
    )
    audit(
        db,
        entity_type="organization",
        entity_id=org.id,
        action="contractor.portfolio_added",
        actor_id=current.id,
        ip=client_ip(request),
    )
    await db.commit()
    return await _contractor_out(db, org, current)


@router.delete(
    "/contractors/{org_id}/portfolio/{photo_id}",
    response_model=ContractorOut,
    summary="Убрать фото из портфолио",
)
async def delete_photo(
    org_id: uuid.UUID, photo_id: uuid.UUID, current: Auth, db: DbSession
) -> ContractorOut:
    org = await _editable(db, current, org_id)
    photo = await db.get(PortfolioPhoto, photo_id)
    if photo is None or photo.org_id != org.id:
        raise Problem(404, "not-found", "Фото не найдено")
    await db.delete(photo)
    await db.commit()
    await get_storage().delete(photo.storage_key)
    return await _contractor_out(db, org, current)


# ---------- режим подбора на объекте ----------


class ModeIn(BaseModel):
    mode: Literal["platform", "market"]


@router.put("/objects/{object_id}/match-mode", summary="Как искать подрядчика")
async def set_mode(
    object_id: uuid.UUID, body: ModeIn, current: Auth, request: Request, db: DbSession
) -> dict[str, str]:
    access = await load_object(db, current, object_id, lock=True)
    if not (access.is_customer or access.is_admin):
        raise Problem(403, "forbidden", "Способ подбора выбирает заказчик")
    obj = access.obj
    if not can_choose_contractor(obj):
        raise Problem(409, "contractor-chosen", "Подрядчик уже выбран")
    if obj.match_mode != body.mode:
        task = await _task_of(db, obj.id)
        if task is not None and task.status == "open":
            task.status = "closed"
        audit(
            db,
            entity_type="object",
            entity_id=obj.id,
            action="object.match_mode_set",
            actor_id=current.id,
            ip=client_ip(request),
            old={"mode": obj.match_mode},
            new={"mode": body.mode},
        )
        obj.match_mode = body.mode
        await db.commit()
    return {"mode": obj.match_mode}


# ---------- заказы и отклики ----------


class TaskIn(BaseModel):
    title: str = Field(min_length=5, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    area_hint: str = Field(min_length=2, max_length=100)
    work_types: list[str] = Field(default_factory=list, max_length=20)
    budget_kop: int | None = Field(default=None, gt=0, le=10**12)
    desired_start: date | None = None
    bids_until: date | None = None


class OrderIn(TaskIn):
    category: Category = "repair"


class DesignerBrief(BaseModel):
    user_id: uuid.UUID
    name: str
    city: str | None
    styles: list[str]
    price_m2_kop: int | None
    cover_url: str | None


class BidOut(BaseModel):
    id: uuid.UUID
    org_id: uuid.UUID | None
    designer_id: uuid.UUID | None = None
    contractor: ContractorCard | None
    designer: DesignerBrief | None = None
    price_kop: int
    days: int
    start_date: date | None
    message: str | None
    status: str
    created_at: datetime


class TaskOut(BaseModel):
    id: uuid.UUID
    object_id: uuid.UUID
    category: str = "repair"
    title: str
    description: str | None
    area_hint: str
    area_m2: float | None
    work_types: list[str]
    budget_kop: int | None
    desired_start: date | None
    bids_until: date | None
    status: str
    created_at: datetime
    bids_count: int
    # Заказчику и администратору — все отклики, исполнителю — только свой.
    bids: list[BidOut]
    my_bid: BidOut | None = None
    # Пакет «Люкс»: на ремонт откликаются только VIP-подрядчики.
    lux: bool = False
    # Когда исполнитель выбран: заказчику — телефон исполнителя, исполнителю — адрес и телефон
    # заказчика. До выбора точного адреса и телефонов никто не видит.
    executor_name: str | None = None
    executor_phone: str | None = None
    address: str | None = None
    customer_phone: str | None = None


async def _task_of(
    db: DbSession, object_id: uuid.UUID, category: str = "repair"
) -> MarketTask | None:
    """Последний заказ объекта этой категории."""
    return (
        await db.execute(
            select(MarketTask)
            .where(MarketTask.object_id == object_id, MarketTask.category == category)
            .order_by(MarketTask.created_at.desc())
            .limit(1)
        )
    ).scalar_one_or_none()


async def _designer_briefs(
    db: DbSession, user_ids: set[uuid.UUID], viewer: uuid.UUID
) -> dict[uuid.UUID, DesignerBrief]:
    if not user_ids:
        return {}
    profiles = list(
        (
            await db.execute(select(DesignerProfile).where(DesignerProfile.user_id.in_(user_ids)))
        ).scalars()
    )
    covers: dict[uuid.UUID, uuid.UUID] = {}
    if profiles:
        for pid, photo_id in (
            await db.execute(
                select(DesignerPhoto.profile_id, DesignerPhoto.id)
                .where(DesignerPhoto.profile_id.in_([p.id for p in profiles]))
                .order_by(DesignerPhoto.created_at)
            )
        ).all():
            covers.setdefault(pid, photo_id)
    return {
        p.user_id: DesignerBrief(
            user_id=p.user_id,
            name=p.display_name,
            city=p.city,
            styles=[STYLE_TITLES.get(s, s) for s in p.styles],
            price_m2_kop=p.price_m2_kop,
            cover_url=signed_file_url("designer", covers[p.id], viewer) if p.id in covers else None,
        )
        for p in profiles
    }


async def _bid_outs(
    db: DbSession, bids: list[MarketBid], viewer: uuid.UUID, with_cards: bool
) -> list[BidOut]:
    cards: dict[uuid.UUID, ContractorCard] = {}
    designers: dict[uuid.UUID, DesignerBrief] = {}
    if with_cards and bids:
        org_ids = {b.org_id for b in bids if b.org_id}
        if org_ids:
            orgs = list(
                (
                    await db.execute(select(Organization).where(Organization.id.in_(org_ids)))
                ).scalars()
            )
            cards = {c.org_id: c for c in await _cards(db, orgs, viewer)}
        designers = await _designer_briefs(
            db, {b.designer_id for b in bids if b.designer_id}, viewer
        )
    return [
        BidOut(
            id=b.id,
            org_id=b.org_id,
            designer_id=b.designer_id,
            contractor=cards.get(b.org_id) if b.org_id else None,
            designer=designers.get(b.designer_id) if b.designer_id else None,
            price_kop=b.price_kop,
            days=b.days,
            start_date=b.start_date,
            message=b.message,
            status=b.status,
            created_at=b.created_at,
        )
        for b in bids
    ]


async def _boss_phone(db: DbSession, org_id: uuid.UUID) -> str | None:
    return await db.scalar(
        select(User.phone)
        .join(OrgMember, OrgMember.user_id == User.id)
        .where(OrgMember.org_id == org_id, OrgMember.role == OrgRole.contractor_admin)
        .order_by(OrgMember.id)
        .limit(1)
    )


async def _bidder_name(db: DbSession, b: MarketBid) -> str | None:
    if b.designer_id:
        prof = await db.scalar(
            select(DesignerProfile).where(DesignerProfile.user_id == b.designer_id)
        )
        return prof.display_name if prof else None
    assert b.org_id is not None
    prof = await db.scalar(select(ContractorProfile).where(ContractorProfile.org_id == b.org_id))
    if prof is not None:
        return prof.display_name
    org = await db.get(Organization, b.org_id)
    return org.legal_name if org else None


def _is_mine(b: MarketBid, current: CurrentUser, my_orgs: set[uuid.UUID]) -> bool:
    return (b.org_id is not None and b.org_id in my_orgs) or b.designer_id == current.id


async def _task_out(db: DbSession, task: MarketTask, current: CurrentUser, owner: bool) -> TaskOut:
    obj = await db.get(RepairObject, task.object_id)
    bids = list(
        (
            await db.execute(
                select(MarketBid)
                .where(MarketBid.task_id == task.id)
                .order_by(MarketBid.price_kop, MarketBid.created_at)
            )
        ).scalars()
    )
    mine_orgs = {o.id for o in _verified_contractors(current, BIDDER_ROLES)}
    mine = next((b for b in bids if _is_mine(b, current, mine_orgs)), None)
    my_out = (await _bid_outs(db, [mine], current.id, False))[0] if mine else None
    out = TaskOut(
        id=task.id,
        object_id=task.object_id,
        category=task.category,
        title=task.title,
        description=task.description,
        area_hint=task.area_hint,
        area_m2=float(obj.area_m2) if obj and obj.area_m2 is not None else None,
        work_types=task.work_types,
        budget_kop=task.budget_kop,
        desired_start=task.desired_start,
        bids_until=task.bids_until,
        status=task.status,
        created_at=task.created_at,
        bids_count=sum(1 for b in bids if b.status != "withdrawn"),
        bids=await _bid_outs(db, bids, current.id, True) if owner else [],
        my_bid=my_out,
        lux=bool(obj and obj.package == "lux"),
    )
    won = next((b for b in bids if b.status == "accepted"), None)
    if won is not None and task.status in ("awarded", "done"):
        if owner or (mine is not None and mine.id == won.id):
            out.executor_name = await _bidder_name(db, won)
        if owner:
            if won.designer_id:
                out.executor_phone = await db.scalar(
                    select(User.phone).where(User.id == won.designer_id)
                )
            elif won.org_id:
                out.executor_phone = await _boss_phone(db, won.org_id)
        if mine is not None and mine.id == won.id and obj is not None:
            out.address = obj.address_text
            out.customer_phone = await db.scalar(
                select(User.phone).where(User.id == obj.customer_id)
            )
    return out


@router.get(
    "/objects/{object_id}/market-task",
    response_model=TaskOut | None,
    summary="Заявка на ремонт и отклики",
)
async def object_task(object_id: uuid.UUID, current: Auth, db: DbSession) -> TaskOut | None:
    access = await load_object(db, current, object_id)
    task = await _task_of(db, object_id)
    if task is None:
        return None
    return await _task_out(db, task, current, access.is_customer or access.is_admin)


@router.get(
    "/objects/{object_id}/market-orders",
    response_model=list[TaskOut],
    summary="Все заказы объекта на маркетплейсе",
)
async def object_orders(object_id: uuid.UUID, current: Auth, db: DbSession) -> list[TaskOut]:
    access = await load_object(db, current, object_id)
    owner = access.is_customer or access.is_admin
    tasks = (
        await db.execute(
            select(MarketTask)
            .where(MarketTask.object_id == object_id)
            .order_by(MarketTask.created_at.desc())
        )
    ).scalars()
    return [await _task_out(db, t, current, owner) for t in tasks]


async def _check_can_publish(db: DbSession, obj: RepairObject, category: str) -> None:
    if category == "repair":
        if obj.match_mode != "market":
            raise Problem(409, "not-market-mode", "Сначала выберите «Выберу подрядчика сам»")
        if not can_choose_contractor(obj):
            raise Problem(409, "contractor-chosen", "Подрядчик уже выбран")
        return
    if obj.status in CLOSED_OBJECT:
        raise Problem(409, "object-closed", "Объект завершён или отменён")
    if category == "design":
        project = await db.scalar(select(DesignProject).where(DesignProject.object_id == obj.id))
        if project is None:
            raise Problem(409, "no-design", "Сначала выберите стиль в дизайн-проекте")
        if await _active_designer(db, obj.id):
            raise Problem(409, "designer-active", "Над проектом уже работает дизайнер")


async def _active_designer(db: DbSession, object_id: uuid.UUID) -> bool:
    n = await db.scalar(
        select(func.count())
        .select_from(DesignerContract)
        .where(
            DesignerContract.object_id == object_id,
            DesignerContract.status.in_(DESIGNER_ACTIVE),
        )
    )
    return bool(n)


async def _publish(
    db: DbSession,
    obj: RepairObject,
    category: str,
    body: TaskIn,
    current: CurrentUser,
    request: Request,
    task: MarketTask | None,
) -> MarketTask:
    work_types = _check_work_types(body.work_types)
    first = task is None or task.status != "open"
    if task is not None and task.status in ("awarded", "done"):
        task = None  # исполнитель по прошлому заказу уже выбран — это новый заказ
    if task is None:
        task = MarketTask(
            id=uuid7(),
            object_id=obj.id,
            category=category,
            title=body.title,
            area_hint=body.area_hint,
        )
        db.add(task)
    for k, v in body.model_dump(exclude={"category"}).items():
        setattr(task, k, v.strip() if isinstance(v, str) else v)
    task.work_types = work_types
    task.status = "open"
    await db.flush()
    audit(
        db,
        entity_type="market_task",
        entity_id=task.id,
        action="market.task_published" if first else "market.task_updated",
        actor_id=current.id,
        ip=client_ip(request),
        new={"title": task.title, "category": category, "budget_kop": task.budget_kop},
    )
    if first:
        notes.notify(
            db,
            await _bidder_ids(
                db, category, work_types, vip_only=obj.package == "lux", exclude=obj.customer_id
            ),
            "market_task",
            area=f"{ORDER_CATEGORIES[category].lower()}, {task.area_hint}",
            url=notes.url("/market"),
        )
    return task


@router.put(
    "/objects/{object_id}/market-task", response_model=TaskOut, summary="Опубликовать заявку"
)
async def put_task(
    object_id: uuid.UUID, body: TaskIn, current: Auth, request: Request, db: DbSession
) -> TaskOut:
    access = await load_object(db, current, object_id, lock=True)
    if not (access.is_customer or access.is_admin):
        raise Problem(403, "forbidden", "Заявку публикует заказчик")
    obj = access.obj
    await _check_can_publish(db, obj, "repair")
    task = await _publish(db, obj, "repair", body, current, request, await _task_of(db, obj.id))
    await db.commit()
    return await _task_out(db, task, current, True)


@router.post(
    "/objects/{object_id}/market-orders",
    response_model=TaskOut,
    status_code=201,
    summary="Разместить заказ: ремонт, дизайн, архитектура, инженерия, отдельные работы",
)
async def post_order(
    object_id: uuid.UUID, body: OrderIn, current: Auth, request: Request, db: DbSession
) -> TaskOut:
    access = await load_object(db, current, object_id, lock=True)
    if not (access.is_customer or access.is_admin):
        raise Problem(403, "forbidden", "Заказ размещает заказчик")
    obj = access.obj
    await _check_can_publish(db, obj, body.category)
    task = await _task_of(db, obj.id, body.category)
    if task is not None and task.status == "open":
        raise Problem(
            409,
            "order-exists",
            "Такой заказ уже опубликован",
            "Измените его или снимите и опубликуйте заново.",
        )
    task = await _publish(db, obj, body.category, body, current, request, task)
    await db.commit()
    return await _task_out(db, task, current, True)


@router.put("/market-tasks/{task_id}", response_model=TaskOut, summary="Изменить открытый заказ")
async def put_order(
    task_id: uuid.UUID, body: TaskIn, current: Auth, request: Request, db: DbSession
) -> TaskOut:
    task = await db.get(MarketTask, task_id, with_for_update=True)
    if task is None:
        raise Problem(404, "not-found", "Заказ не найден")
    access = await load_object(db, current, task.object_id, lock=True)
    if not (access.is_customer or access.is_admin):
        raise Problem(403, "forbidden", "Заказ меняет заказчик")
    if task.status != "open":
        raise Problem(409, "task-closed", "Заказ уже закрыт")
    task = await _publish(db, access.obj, task.category, body, current, request, task)
    await db.commit()
    return await _task_out(db, task, current, True)


async def _bidder_ids(
    db: DbSession,
    category: str,
    work_types: list[str],
    vip_only: bool = False,
    exclude: uuid.UUID | None = None,
) -> list[uuid.UUID]:
    """Кому сообщить о новом заказе: исполнители, которые такие заказы берут."""
    if category == "design":
        ids = (
            await db.execute(
                select(DesignerProfile.user_id).where(
                    DesignerProfile.verified_at.is_not(None),
                    DesignerProfile.accepts_projects.is_(True),
                )
            )
        ).scalars()
        return [u for u in ids if u != exclude]
    kinds = BIDDER_KINDS[category]
    kind_ok = ContractorProfile.kind.in_(list(kinds))
    if DEFAULT_KIND in kinds:
        kind_ok = ContractorProfile.id.is_(None) | kind_ok
    stmt = (
        select(OrgMember.user_id)
        .join(Organization, Organization.id == OrgMember.org_id)
        .outerjoin(ContractorProfile, ContractorProfile.org_id == Organization.id)
        .where(
            Organization.type == OrgType.contractor,
            Organization.verified_at.is_not(None),
            Organization.deleted_at.is_(None),
            OrgMember.role == OrgRole.contractor_admin,
            (ContractorProfile.id.is_(None)) | ContractorProfile.accepts_tasks.is_(True),
            kind_ok,
        )
    )
    if vip_only and category in ("repair", "works"):
        stmt = stmt.where(Organization.vip_at.is_not(None))
    if work_types:
        # Без профиля — шлём всем; с профилем — если есть хотя бы один нужный вид работ.
        stmt = stmt.where(
            ContractorProfile.id.is_(None)
            | (func.jsonb_array_length(ContractorProfile.specializations) == 0)
            | ContractorProfile.specializations.has_any(pg_array(work_types))
        )
    return [u for u in dict.fromkeys((await db.execute(stmt)).scalars()) if u != exclude]


@router.post("/market-tasks/{task_id}/close", response_model=TaskOut, summary="Снять заказ")
async def close_task(task_id: uuid.UUID, current: Auth, request: Request, db: DbSession) -> TaskOut:
    task = await db.get(MarketTask, task_id, with_for_update=True)
    if task is None:
        raise Problem(404, "not-found", "Заявка не найдена")
    access = await load_object(db, current, task.object_id)
    if not (access.is_customer or access.is_admin):
        raise Problem(403, "forbidden", "Заявку снимает заказчик")
    if task.status == "open":
        task.status = "closed"
        audit(
            db,
            entity_type="market_task",
            entity_id=task.id,
            action="market.task_closed",
            actor_id=current.id,
            ip=client_ip(request),
        )
        await db.commit()
    return await _task_out(db, task, current, True)


@router.post(
    "/market-tasks/{task_id}/done", response_model=TaskOut, summary="Работа по заказу сдана"
)
async def done_task(task_id: uuid.UUID, current: Auth, request: Request, db: DbSession) -> TaskOut:
    task = await db.get(MarketTask, task_id, with_for_update=True)
    if task is None:
        raise Problem(404, "not-found", "Заказ не найден")
    access = await load_object(db, current, task.object_id)
    if not (access.is_customer or access.is_admin):
        raise Problem(403, "forbidden", "Сдачу работы отмечает заказчик")
    if task.category in ("repair", "design"):
        raise Problem(
            409,
            "use-object-flow",
            "Ремонт и дизайн-проект принимаются на странице объекта",
            "Ремонт — по этапам и актам, дизайн-проект — утверждением у дизайнера.",
        )
    if task.status != "awarded":
        raise Problem(409, "task-not-awarded", "Исполнитель по заказу ещё не выбран")
    task.status = "done"
    audit(
        db,
        entity_type="market_task",
        entity_id=task.id,
        action="market.task_done",
        actor_id=current.id,
        ip=client_ip(request),
    )
    await db.commit()
    return await _task_out(db, task, current, True)


async def _kinds(db: DbSession, orgs: list[Organization]) -> dict[uuid.UUID, str]:
    if not orgs:
        return {}
    rows = dict(
        (
            await db.execute(
                select(ContractorProfile.org_id, ContractorProfile.kind).where(
                    ContractorProfile.org_id.in_([o.id for o in orgs])
                )
            )
        ).all()
    )
    return {o.id: rows.get(o.id, DEFAULT_KIND) for o in orgs}


async def _my_designer(db: DbSession, current: CurrentUser) -> DesignerProfile | None:
    prof = await db.scalar(select(DesignerProfile).where(DesignerProfile.user_id == current.id))
    return prof if prof is not None and prof.verified_at is not None else None


@router.get("/market/tasks", response_model=list[TaskOut], summary="Открытые заказы")
async def open_tasks(current: Auth, db: DbSession) -> list[TaskOut]:
    orgs = _verified_contractors(current, BIDDER_ROLES)
    designer = await _my_designer(db, current)
    if not (current.is_platform_admin or orgs or designer):
        raise Problem(
            403,
            "forbidden",
            "Заказы видят проверенные исполнители",
            "Пройдите проверку организации или профиля дизайнера у администратора платформы.",
        )
    stmt = (
        select(MarketTask)
        .join(RepairObject, RepairObject.id == MarketTask.object_id)
        .where(MarketTask.status == "open")
        .order_by(MarketTask.created_at.desc())
        .limit(100)
    )
    if not current.is_platform_admin:
        kinds = set((await _kinds(db, orgs)).values())
        cats = [c for c in ORDER_CATEGORIES if c != "design" and any(can_bid(c, k) for k in kinds)]
        if designer:
            cats.append("design")
        stmt = stmt.where(MarketTask.category.in_(cats), RepairObject.customer_id != current.id)
        if not any(o.vip_at for o in orgs):
            stmt = stmt.where(
                ~((RepairObject.package == "lux") & MarketTask.category.in_(["repair", "works"]))
            )
    tasks = (await db.execute(stmt)).scalars()
    return [await _task_out(db, t, current, False) for t in tasks]


@router.get("/market/my-orders", response_model=list[TaskOut], summary="Заказы, где выбрали меня")
async def my_orders(current: Auth, db: DbSession) -> list[TaskOut]:
    orgs = [o.id for o in _verified_contractors(current, BIDDER_ROLES)]
    cond = MarketBid.designer_id == current.id
    if orgs:
        cond = cond | MarketBid.org_id.in_(orgs)
    tasks = (
        await db.execute(
            select(MarketTask)
            .join(MarketBid, MarketBid.task_id == MarketTask.id)
            .where(cond, MarketBid.status == "accepted")
            .order_by(MarketTask.awarded_at.desc().nulls_last())
            .limit(100)
        )
    ).scalars()
    return [await _task_out(db, t, current, False) for t in tasks]


class BidIn(BaseModel):
    org_id: uuid.UUID | None = None
    price_kop: int = Field(gt=0, le=10**12)
    days: int = Field(ge=1, le=730)
    start_date: date | None = None
    message: str | None = Field(default=None, max_length=2000)


@router.post(
    "/market-tasks/{task_id}/bids", response_model=TaskOut, status_code=201, summary="Откликнуться"
)
async def bid(
    task_id: uuid.UUID, body: BidIn, current: Auth, request: Request, db: DbSession
) -> TaskOut:
    task = await db.get(MarketTask, task_id, with_for_update=True)
    if task is None:
        raise Problem(404, "not-found", "Заявка не найдена")
    task_obj = await db.get(RepairObject, task.object_id)
    assert task_obj is not None
    if task.category == "design":
        prof = await _my_designer(db, current)
        if prof is None:
            raise Problem(403, "forbidden", "На дизайн-проект откликаются проверенные дизайнеры")
        if task.status != "open":
            raise Problem(409, "task-closed", "Заявка уже закрыта")
        if task_obj.customer_id == current.id:
            raise Problem(422, "self-bid", "Нельзя откликнуться на свой заказ")
        where = MarketBid.designer_id == current.id
        who: dict[str, uuid.UUID | None] = {"designer_id": current.id, "org_id": None}
    else:
        all_orgs = _verified_contractors(current, BIDDER_ROLES)
        kinds = await _kinds(db, all_orgs)
        orgs = [o for o in all_orgs if can_bid(task.category, kinds[o.id])]
        if body.org_id is not None:
            orgs = [o for o in orgs if o.id == body.org_id]
        if not orgs:
            if all_orgs:
                raise Problem(
                    403,
                    "wrong-category",
                    "Такие заказы берут другие исполнители",
                    f"Заказ «{ORDER_CATEGORIES[task.category]}». "
                    "Вид исполнителя меняется в профиле.",
                )
            raise Problem(403, "forbidden", "Откликаются проверенные подрядчики")
        if len(orgs) > 1:
            raise Problem(422, "org-required", "Укажите, от какой организации отклик")
        org = orgs[0]
        if task.status != "open":
            raise Problem(409, "task-closed", "Заявка уже закрыта")
        lux_task = task_obj.package == "lux" and task.category in ("repair", "works")
        if lux_task and org.vip_at is None:
            raise Problem(403, "not-vip", "На ремонт «Люкс» откликаются VIP-подрядчики")
        where = MarketBid.org_id == org.id
        who = {"designer_id": None, "org_id": org.id}
    existing = (
        await db.execute(select(MarketBid).where(MarketBid.task_id == task.id, where))
    ).scalar_one_or_none()
    if existing is None:
        existing = MarketBid(id=uuid7(), task_id=task.id, author_id=current.id, **who)
        db.add(existing)
        first = True
    else:
        first = existing.status == "withdrawn"
    existing.price_kop, existing.days = body.price_kop, body.days
    existing.start_date, existing.message = body.start_date, (body.message or "").strip() or None
    existing.status, existing.author_id = "submitted", current.id
    await db.flush()
    audit(
        db,
        entity_type="market_bid",
        entity_id=existing.id,
        action="market.bid_submitted" if first else "market.bid_updated",
        actor_id=current.id,
        ip=client_ip(request),
        new={"price_kop": body.price_kop, "days": body.days},
    )
    if first:
        notes.notify(
            db,
            [task_obj.customer_id],
            "market_bid",
            address=task_obj.address_text,
            price=notes.rub(body.price_kop),
            url=notes.url(f"/objects/{task_obj.id}#market"),
        )
    await db.commit()
    return await _task_out(db, task, current, False)


@router.post("/market-bids/{bid_id}/withdraw", response_model=TaskOut, summary="Отозвать отклик")
async def withdraw(bid_id: uuid.UUID, current: Auth, request: Request, db: DbSession) -> TaskOut:
    b = await db.get(MarketBid, bid_id, with_for_update=True)
    mine = b is not None and (
        b.designer_id == current.id
        or (b.org_id is not None and bool(BIDDER_ROLES & current.roles_in_org(b.org_id)))
    )
    if b is None or not mine:
        raise Problem(404, "not-found", "Отклик не найден")
    if b.status != "submitted":
        raise Problem(409, "bid-final", "Отклик уже рассмотрен")
    b.status = "withdrawn"
    audit(
        db,
        entity_type="market_bid",
        entity_id=b.id,
        action="market.bid_withdrawn",
        actor_id=current.id,
        ip=client_ip(request),
    )
    await db.commit()
    task = await db.get(MarketTask, b.task_id)
    assert task is not None
    return await _task_out(db, task, current, False)


@router.post("/market-bids/{bid_id}/accept", response_model=TaskOut, summary="Выбрать исполнителя")
async def accept(bid_id: uuid.UUID, current: Auth, request: Request, db: DbSession) -> TaskOut:
    b = await db.get(MarketBid, bid_id, with_for_update=True)
    if b is None:
        raise Problem(404, "not-found", "Отклик не найден")
    task = await db.get(MarketTask, b.task_id, with_for_update=True)
    assert task is not None
    access = await load_object(db, current, task.object_id, lock=True)
    if not (access.is_customer or access.is_admin):
        raise Problem(403, "forbidden", "Исполнителя выбирает заказчик")
    obj = access.obj
    if task.status != "open" or b.status != "submitted":
        raise Problem(409, "task-closed", "Заявка или отклик уже неактуальны")
    ip = client_ip(request)
    if task.category == "design":
        assert b.designer_id is not None
        if await _active_designer(db, obj.id):
            raise Problem(409, "designer-active", "Над проектом уже работает дизайнер")
        prof = await db.scalar(
            select(DesignerProfile).where(DesignerProfile.user_id == b.designer_id)
        )
        if prof is None or prof.verified_at is None:
            raise Problem(409, "designer-not-verified", "Дизайнер ещё не прошёл проверку")
        # Дальше — обычная работа дизайнера по «Ремонту с душой»: заказчик оплачивает резерв в
        # безопасной сделке, дизайнер начинает, деньги уходят ему после утверждения проекта.
        contract = DesignerContract(
            id=uuid7(),
            object_id=obj.id,
            designer_id=b.designer_id,
            status="funding",
            message=b.message,
            fee_kop=b.price_kop,
            days=b.days,
            room_notes={},
        )
        db.add(contract)
        obj.soul = True
        await db.flush()
        await start_funding(
            db, contract, obj, current.id, request.headers.get("idempotency-key"), ip
        )
        winners = [b.designer_id]
    else:
        assert b.org_id is not None
        org = await _contractor(db, b.org_id)
        if org.verified_at is None:
            raise Problem(409, "org-not-verified", "Подрядчик ещё не прошёл проверку")
        if task.category == "repair":
            if not can_choose_contractor(obj):
                raise Problem(409, "contractor-chosen", "Подрядчик уже выбран")
            if obj.package == "lux" and org.vip_at is None:
                raise Problem(409, "contractor-not-vip", "Для «Люкс» выберите VIP-подрядчика")
            obj.contractor_org_id = org.id
            await contractor_assigned(db, obj, org.id)
            audit(
                db,
                entity_type="object",
                entity_id=obj.id,
                action="object.contractor_set",
                actor_id=current.id,
                ip=ip,
                old={"contractor_org_id": None},
                new={"contractor_org_id": org.id, "via": "market", "bid_id": b.id},
            )
            notes.notify(
                db,
                await notes.org_member_ids(db, org.id, BIDDER_ROLES),
                "market_won",
                address=obj.address_text,
                url=notes.url(f"/objects/{obj.id}"),
            )
        else:
            notes.notify(
                db,
                await notes.org_member_ids(db, org.id, BIDDER_ROLES),
                "market_won_order",
                title=task.title,
                url=notes.url("/market#mine"),
            )
        winners = []
    others = list(
        (
            await db.execute(
                select(MarketBid).where(
                    MarketBid.task_id == task.id,
                    MarketBid.id != b.id,
                    MarketBid.status == "submitted",
                )
            )
        ).scalars()
    )
    for o in others:
        o.status = "rejected"
    b.status = "accepted"
    task.status, task.awarded_bid_id, task.awarded_at = "awarded", b.id, utcnow()
    audit(
        db,
        entity_type="market_bid",
        entity_id=b.id,
        action="market.bid_accepted",
        actor_id=current.id,
        ip=ip,
        new={"price_kop": b.price_kop, "days": b.days, "category": task.category},
    )
    for o in others:
        losers = (
            await notes.org_member_ids(db, o.org_id, BIDDER_ROLES) if o.org_id else [o.designer_id]
        )
        notes.notify(
            db,
            [u for u in losers if u not in winners],
            "market_lost",
            title=task.title,
            url=notes.url("/market"),
        )
    await db.commit()
    return await _task_out(db, task, current, True)


# ---------- отзывы ----------


class ReviewIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    text: str | None = Field(default=None, max_length=2000)
    # Кого оценить: по умолчанию — подрядчика объекта. Можно оценить и прежнего подрядчика
    # после замены, и исполнителя сданного отдельного заказа.
    org_id: uuid.UUID | None = None


async def _reviewable(
    db: DbSession, obj: RepairObject, org_id: uuid.UUID | None
) -> tuple[uuid.UUID, uuid.UUID | None]:
    """Кого заказчик может оценить на этом объекте. Возвращает (организация, заказ)."""
    if org_id is None or org_id == obj.contractor_org_id:
        if obj.contractor_org_id is None or obj.status != ObjectStatus.completed:
            raise Problem(409, "object-not-completed", "Оценить можно после завершения ремонта")
        return obj.contractor_org_id, None
    replaced = await db.scalar(
        select(func.count())
        .select_from(ContractorChange)
        .where(ContractorChange.object_id == obj.id, ContractorChange.old_org_id == org_id)
    )
    if replaced:
        return org_id, None
    task_id = await db.scalar(
        select(MarketTask.id)
        .join(MarketBid, MarketBid.id == MarketTask.awarded_bid_id)
        .where(
            MarketTask.object_id == obj.id,
            MarketTask.status == "done",
            MarketBid.org_id == org_id,
        )
        .limit(1)
    )
    if task_id is None:
        raise Problem(409, "not-reviewable", "Оценить можно исполнителя, который работал у вас")
    return org_id, task_id


@router.post(
    "/objects/{object_id}/contractor-review",
    response_model=ReviewOut,
    status_code=201,
    summary="Оценить подрядчика",
)
async def review(
    object_id: uuid.UUID, body: ReviewIn, current: Auth, request: Request, db: DbSession
) -> ReviewOut:
    access = await load_object(db, current, object_id)
    if not access.is_customer:
        raise Problem(403, "forbidden", "Оценку ставит заказчик")
    obj = access.obj
    org_id, task_id = await _reviewable(db, obj, body.org_id)
    exists = await db.scalar(
        select(func.count())
        .select_from(ContractorReview)
        .where(
            ContractorReview.object_id == obj.id,
            ContractorReview.author_id == current.id,
            ContractorReview.org_id == org_id,
        )
    )
    if exists:
        raise Problem(409, "already-reviewed", "Вы уже оценили этого исполнителя")
    r = ContractorReview(
        id=uuid7(),
        org_id=org_id,
        object_id=obj.id,
        author_id=current.id,
        task_id=task_id,
        rating=body.rating,
        text=(body.text or "").strip() or None,
    )
    db.add(r)
    await db.flush()
    avg = await db.scalar(
        select(func.avg(ContractorReview.rating)).where(ContractorReview.org_id == org_id)
    )
    org = await db.get(Organization, org_id)
    if org is not None and avg is not None:
        org.rating = round(avg, 2)
    audit(
        db,
        entity_type="object",
        entity_id=obj.id,
        action="object.contractor_reviewed",
        actor_id=current.id,
        ip=client_ip(request),
        new={"rating": body.rating, "org_id": org_id},
    )
    await db.commit()
    await db.refresh(r)
    return ReviewOut(rating=r.rating, text=r.text, created_at=r.created_at, org_id=r.org_id)


@router.get(
    "/objects/{object_id}/contractor-review",
    response_model=ReviewOut | None,
    summary="Моя оценка подрядчика",
)
async def my_review(
    object_id: uuid.UUID, current: Auth, db: DbSession, org_id: uuid.UUID | None = None
) -> ReviewOut | None:
    access = await load_object(db, current, object_id)
    target = org_id or access.obj.contractor_org_id
    if target is None:
        return None
    r = (
        await db.execute(
            select(ContractorReview).where(
                ContractorReview.object_id == object_id,
                ContractorReview.author_id == current.id,
                ContractorReview.org_id == target,
            )
        )
    ).scalar_one_or_none()
    return (
        ReviewOut(rating=r.rating, text=r.text, created_at=r.created_at, org_id=r.org_id)
        if r
        else None
    )
