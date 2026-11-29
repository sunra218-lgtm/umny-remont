"""Каталоги магазинов для дизайн-проекта: подключение фида, обновление, загрузка файла.

Ведут администратор и менеджер закупок. Наружу уходит только запрос фида по адресу магазина.
"""

import re
import uuid
from datetime import datetime
from typing import Any

from fastapi import APIRouter, File, Request, Response, UploadFile
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select

from app.core.audit import audit
from app.core.deps import Auth, CurrentUser, DbSession, client_ip
from app.core.ids import uuid7
from app.core.problems import Problem
from app.models import DesignMaterial, StoreFeed
from app.models.enums import OrgRole
from app.modules.design import stores

router = APIRouter(tags=["design"])

XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _editor(current: CurrentUser) -> None:
    if not current.has_platform_role(OrgRole.platform_admin, OrgRole.procurement_manager):
        raise Problem(403, "forbidden", "Каталоги магазинов ведут администратор и менеджер закупок")


class StoreIn(BaseModel):
    title: str = Field(min_length=2, max_length=100)
    url: str | None = Field(default=None, max_length=500)

    @field_validator("url")
    @classmethod
    def _url(cls, v: str | None) -> str | None:
        v = (v or "").strip() or None
        if v and not v.startswith("https://"):
            raise ValueError("Адрес фида должен начинаться с https://")
        return v


class StorePatch(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=100)
    url: str | None = Field(default=None, max_length=500)
    is_active: bool | None = None


class StoreOut(BaseModel):
    id: uuid.UUID
    code: str
    title: str
    url: str | None
    is_active: bool
    last_run_at: datetime | None
    last_result: dict[str, Any] | None
    items: int


async def _out(db: DbSession, f: StoreFeed) -> StoreOut:
    items = await db.scalar(
        select(func.count())
        .select_from(DesignMaterial)
        .where(DesignMaterial.source == f.code, DesignMaterial.is_active.is_(True))
    )
    return StoreOut(
        id=f.id,
        code=f.code,
        title=f.title,
        url=f.url,
        is_active=f.is_active,
        last_run_at=f.last_run_at,
        last_result=f.last_result,
        items=items or 0,
    )


def _slug(title: str) -> str:
    table = str.maketrans(
        "абвгдеёжзийклмнопрстуфхцчшщъыьэюя",
        "abvgdeejziiklmnoprstufhccss_y_eua",
    )
    s = re.sub(r"[^a-z0-9]+", "-", title.lower().translate(table)).strip("-")
    return (s or "store")[:20]


@router.get("/design/stores", response_model=list[StoreOut], summary="Подключённые магазины")
async def list_stores(current: Auth, db: DbSession) -> list[StoreOut]:
    _editor(current)
    rows = (await db.execute(select(StoreFeed).order_by(StoreFeed.created_at))).scalars()
    return [await _out(db, f) for f in rows]


@router.post(
    "/design/stores", response_model=StoreOut, status_code=201, summary="Подключить магазин"
)
async def add_store(body: StoreIn, current: Auth, request: Request, db: DbSession) -> StoreOut:
    _editor(current)
    base = _slug(body.title)
    code = base
    n = 2
    while await db.scalar(select(StoreFeed.id).where(StoreFeed.code == code)):
        code = f"{base}-{n}"
        n += 1
    f = StoreFeed(id=uuid7(), code=code, title=body.title.strip(), url=body.url)
    db.add(f)
    audit(
        db,
        entity_type="store_feed",
        entity_id=f.id,
        action="store_feed.created",
        actor_id=current.id,
        ip=client_ip(request),
        new={"title": f.title, "url": f.url},
    )
    await db.commit()
    return await _out(db, f)


async def _feed(db: DbSession, store_id: uuid.UUID) -> StoreFeed:
    f = await db.get(StoreFeed, store_id, with_for_update=True)
    if f is None:
        raise Problem(404, "not-found", "Магазин не найден")
    return f


@router.patch("/design/stores/{store_id}", response_model=StoreOut, summary="Изменить магазин")
async def patch_store(
    store_id: uuid.UUID, body: StorePatch, current: Auth, request: Request, db: DbSession
) -> StoreOut:
    _editor(current)
    f = await _feed(db, store_id)
    changes = body.model_dump(exclude_unset=True)
    if "url" in changes:
        changes["url"] = StoreIn(title=f.title, url=changes["url"]).url
    for k, v in changes.items():
        if v is not None or k == "url":
            setattr(f, k, v)
    if changes.get("is_active") is False:
        # Магазин отключили: его товары больше не предлагаем.
        rows = await db.execute(
            select(DesignMaterial).where(
                DesignMaterial.source == f.code, DesignMaterial.is_active.is_(True)
            )
        )
        for m in rows.scalars():
            m.is_active = False
    audit(
        db,
        entity_type="store_feed",
        entity_id=f.id,
        action="store_feed.updated",
        actor_id=current.id,
        ip=client_ip(request),
        new={k: v for k, v in changes.items()},
    )
    await db.commit()
    return await _out(db, f)


class ImportOut(BaseModel):
    store: StoreOut
    added: int
    updated: int
    hidden: int
    skipped: int
    problems: list[str]


async def _finish(
    db: DbSession, f: StoreFeed, st: stores.ImportStats, current: CurrentUser, request: Request
) -> ImportOut:
    audit(
        db,
        entity_type="store_feed",
        entity_id=f.id,
        action="store_feed.imported",
        actor_id=current.id,
        ip=client_ip(request),
        new={k: v for k, v in st.as_dict().items() if k != "problems"},
    )
    await db.commit()
    return ImportOut(store=await _out(db, f), **st.as_dict())


@router.post(
    "/design/stores/{store_id}/refresh", response_model=ImportOut, summary="Обновить из фида"
)
async def refresh_store(
    store_id: uuid.UUID, current: Auth, request: Request, db: DbSession
) -> ImportOut:
    _editor(current)
    f = await _feed(db, store_id)
    if not f.is_active:
        raise Problem(409, "store-off", "Магазин отключён")
    try:
        st = await stores.refresh_feed(db, f)
    except stores.FeedError as exc:
        await db.commit()  # сохраняем, почему не получилось
        raise Problem(422, "feed-failed", "Каталог не обновлён", str(exc)) from None
    return await _finish(db, f, st, current, request)


@router.post(
    "/design/stores/{store_id}/upload",
    response_model=ImportOut,
    summary="Загрузить каталог файлом (YML, Excel или CSV)",
)
async def upload_store(
    store_id: uuid.UUID,
    current: Auth,
    request: Request,
    db: DbSession,
    file: UploadFile = File(...),
) -> ImportOut:
    _editor(current)
    f = await _feed(db, store_id)
    if not f.is_active:
        raise Problem(409, "store-off", "Магазин отключён")
    data = await file.read(stores.MAX_FEED_BYTES + 1)
    if len(data) > stores.MAX_FEED_BYTES:
        raise Problem(413, "file-too-large", "Файл больше 60 МБ")
    try:
        parsed = stores.parse_any(data, file.filename or "")
    except stores.FeedError as exc:
        raise Problem(422, "feed-failed", "Каталог не загружен", str(exc)) from None
    st = await stores.import_offers(db, f, parsed)
    return await _finish(db, f, st, current, request)


@router.get(
    "/design/stores/template.xlsx",
    summary="Шаблон Excel для каталога магазина",
    response_class=Response,
)
async def store_template(current: Auth) -> Response:
    return Response(
        stores.table_template(),
        media_type=XLSX_TYPE,
        headers={"Content-Disposition": 'attachment; filename="katalog-magazina.xlsx"'},
    )
