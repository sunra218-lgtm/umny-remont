"""Условия партнёрской программы. Администратор меняет их в админке (вкладка «Партнёры»).

Значения по умолчанию — из плана запуска (декабрь 2026): 10% от оплат приведённого клиента
платформе за первые 12 месяцев, риэлторам визуализации для 3 объектов в месяц, первым
100 строителям пакет «Свой объект» на первый объект бесплатно.
"""

from decimal import Decimal

from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import SiteSetting

SETTING_KEY = "partners"
# Версии совпадают с текстами на сайте: web/app/(site)/legal/partner-offer и partner-consent.
OFFER_VERSION = "2026-12-v1"
PAYOUT_CONSENT_VERSION = "2026-12-v1"


class PartnerConfig(BaseModel):
    enabled: bool = True
    # Процент от каждой оплаты услуг платформы приведённым клиентом.
    rate_pct: Decimal = Field(default=Decimal("10"), ge=0, le=50, decimal_places=2)
    # Сколько месяцев после регистрации клиента его оплаты приносят вознаграждение.
    months: int = Field(default=12, ge=1, le=120)
    # Сколько дней начисление ждёт: за это время клиент может вернуть оплату.
    hold_days: int = Field(default=14, ge=0, le=90)
    # Сколько дней браузер помнит переход по ссылке партнёра.
    cookie_days: int = Field(default=90, ge=1, le=365)
    # Сколько дней после регистрации клиент может сам ввести код партнёра.
    code_days: int = Field(default=14, ge=0, le=90)
    # Минимальная сумма выплаты в рублях (для других валют — по договорённости).
    min_payout_rub: int = Field(default=1000, ge=0, le=1_000_000)
    # Риэлторам: бесплатные визуализации Миры для N объектов в месяц.
    realtor_free_objects: int = Field(default=3, ge=0, le=100)
    # Строителям: пакет «Свой объект» на первый объект бесплатно для первых N организаций.
    builder_first_free: bool = True
    builder_first_free_limit: int = Field(default=100, ge=0, le=100_000)


async def load(db: AsyncSession) -> PartnerConfig:
    row = await db.get(SiteSetting, SETTING_KEY)
    if row and row.value:
        try:
            return PartnerConfig.model_validate(row.value)
        except ValueError:
            pass  # испорченные настройки не должны ломать оплату: берём значения по умолчанию
    return PartnerConfig()


async def save(db: AsyncSession, cfg: PartnerConfig) -> None:
    value = cfg.model_dump(mode="json")
    row = await db.get(SiteSetting, SETTING_KEY)
    if row is None:
        db.add(SiteSetting(key=SETTING_KEY, value=value))
    else:
        row.value = value
