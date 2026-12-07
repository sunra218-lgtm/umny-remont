"""Фирменный стиль сайта и кабинетов: администратор переключает его в админке.

Стиль хранится в базе, поэтому переключение действует сразу для всех посетителей и не
требует выкладки. Логотипы, цвета и шрифты каждого стиля лежат во фронтенде (web/data/brands.ts).
"""

from typing import Literal, get_args

from fastapi import APIRouter, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.audit import audit
from app.core.config import get_settings
from app.core.deps import DbSession, PlatformAdmin, client_ip
from app.core.problems import Problem
from app.models import SiteSetting

router = APIRouter(tags=["site"])

Brand = Literal["ma", "tide", "titanium", "faza", "storony"]
BRANDS: tuple[str, ...] = get_args(Brand)
DEFAULT_BRAND: Brand = "faza"


class SiteSettingsOut(BaseModel):
    brand: Brand
    # Принимает ли сайт заявки и новые регистрации (переключатель «Приём заявок» в админке).
    intake_open: bool
    # Показывать ли публичную страницу /servis «Сервис и тарифы» и ссылки на неё.
    servis_page: bool = True


class IntakeIn(BaseModel):
    open: bool


class BrandIn(BaseModel):
    brand: Brand


class ServisPageIn(BaseModel):
    on: bool


async def _brand(db: DbSession) -> Brand:
    row = await db.get(SiteSetting, "brand")
    value = row.value if row else None
    return value if value in BRANDS else DEFAULT_BRAND  # type: ignore[return-value]


async def intake_open(db: AsyncSession) -> bool:
    row = await db.get(SiteSetting, "intake")
    if row is None or not isinstance(row.value, bool):
        return get_settings().intake_default_open
    return row.value


async def servis_page_on(db: AsyncSession) -> bool:
    row = await db.get(SiteSetting, "servis_page")
    return row.value if row is not None and isinstance(row.value, bool) else True


async def _settings(db: AsyncSession) -> SiteSettingsOut:
    return SiteSettingsOut(
        brand=await _brand(db),  # type: ignore[arg-type]
        intake_open=await intake_open(db),
        servis_page=await servis_page_on(db),
    )


async def require_intake(db: AsyncSession) -> None:
    """Пока приём закрыт, персональные данные новых людей не собираем."""
    if not await intake_open(db):
        raise Problem(
            403,
            "intake-closed",
            "Скоро запуск",
            "Мы пока не принимаем заявки и новые регистрации. Загляните чуть позже.",
        )


@router.get("/site/settings", response_model=SiteSettingsOut, summary="Настройки сайта")
async def get_site_settings(db: DbSession) -> SiteSettingsOut:
    return await _settings(db)


@router.put("/admin/site/intake", response_model=SiteSettingsOut, summary="Приём заявок")
async def set_intake(
    body: IntakeIn, current: PlatformAdmin, request: Request, db: DbSession
) -> SiteSettingsOut:
    old = await intake_open(db)
    row = await db.get(SiteSetting, "intake")
    if row is None:
        db.add(SiteSetting(key="intake", value=body.open))
    else:
        row.value = body.open
    audit(
        db,
        entity_type="site_setting",
        entity_id=None,
        action="intake_changed",
        actor_id=current.user.id,
        ip=client_ip(request),
        old={"open": old},
        new={"open": body.open},
    )
    await db.commit()
    return await _settings(db)


@router.put("/admin/site/brand", response_model=SiteSettingsOut, summary="Сменить фирменный стиль")
async def set_brand(
    body: BrandIn, current: PlatformAdmin, request: Request, db: DbSession
) -> SiteSettingsOut:
    old = await _brand(db)
    row = await db.get(SiteSetting, "brand")
    if row is None:
        db.add(SiteSetting(key="brand", value=body.brand))
    else:
        row.value = body.brand
    audit(
        db,
        entity_type="site_setting",
        entity_id=None,
        action="brand_changed",
        actor_id=current.user.id,
        ip=client_ip(request),
        old={"brand": old},
        new={"brand": body.brand},
    )
    await db.commit()
    return await _settings(db)


@router.put(
    "/admin/site/servis-page", response_model=SiteSettingsOut, summary="Страница «Сервис и тарифы»"
)
async def set_servis_page(
    body: ServisPageIn, current: PlatformAdmin, request: Request, db: DbSession
) -> SiteSettingsOut:
    old = await servis_page_on(db)
    row = await db.get(SiteSetting, "servis_page")
    if row is None:
        db.add(SiteSetting(key="servis_page", value=body.on))
    else:
        row.value = body.on
    audit(
        db,
        entity_type="site_setting",
        entity_id=None,
        action="servis_page_changed",
        actor_id=current.user.id,
        ip=client_ip(request),
        old={"on": old},
        new={"on": body.on},
    )
    await db.commit()
    return await _settings(db)
