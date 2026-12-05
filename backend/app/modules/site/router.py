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


class IntakeIn(BaseModel):
    open: bool


class BrandIn(BaseModel):
    brand: Brand


async def _brand(db: DbSession) -> Brand:
    row = await db.get(SiteSetting, "brand")
    value = row.value if row else None
    return value if value in BRANDS else DEFAULT_BRAND  # type: ignore[return-value]


async def intake_open(db: AsyncSession) -> bool:
    row = await db.get(SiteSetting, "intake")
    if row is None or not isinstance(row.value, bool):
        return get_settings().intake_default_open
    return row.value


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
    return SiteSettingsOut(brand=await _brand(db), intake_open=await intake_open(db))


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
    return SiteSettingsOut(brand=await _brand(db), intake_open=body.open)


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
    return SiteSettingsOut(brand=body.brand, intake_open=await intake_open(db))
