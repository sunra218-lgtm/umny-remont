"""Фирменный стиль сайта и кабинетов: администратор переключает его в админке.

Стиль хранится в базе, поэтому переключение действует сразу для всех посетителей и не
требует выкладки. Логотипы, цвета и шрифты каждого стиля лежат во фронтенде (web/data/brands.ts).
"""

from typing import Literal, get_args

from fastapi import APIRouter, Request
from pydantic import BaseModel

from app.core.audit import audit
from app.core.deps import DbSession, PlatformAdmin, client_ip
from app.models import SiteSetting

router = APIRouter(tags=["site"])

Brand = Literal["ma", "tide", "titanium", "faza", "storony"]
BRANDS: tuple[str, ...] = get_args(Brand)
DEFAULT_BRAND: Brand = "faza"


class SiteSettingsOut(BaseModel):
    brand: Brand


class BrandIn(BaseModel):
    brand: Brand


async def _brand(db: DbSession) -> Brand:
    row = await db.get(SiteSetting, "brand")
    value = row.value if row else None
    return value if value in BRANDS else DEFAULT_BRAND  # type: ignore[return-value]


@router.get("/site/settings", response_model=SiteSettingsOut, summary="Настройки сайта")
async def get_site_settings(db: DbSession) -> SiteSettingsOut:
    return SiteSettingsOut(brand=await _brand(db))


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
    return SiteSettingsOut(brand=body.brand)
