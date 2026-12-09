"""Выключатели и настройки «Заезжай и живи». Администратор меняет их в админке
(вкладка «Заезжай и живи»), действуют сразу для всех объектов. На отдельном объекте модуль
включается и выключается в блоке «Что делает сервис» (модуль ``movein``)."""

from pydantic import BaseModel, Field, field_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain.movein import DEFAULT_TIER_FACTORS, TIERS
from app.models import SiteSetting

SETTING_KEY = "movein"


class MoveinConfig(BaseModel):
    # Вся функция: выключена — раздела нет ни у кого, модуль на объектах не показывается.
    enabled: bool = True
    # Предложение на странице объекта, когда принят последний этап ремонта.
    offer_after_acceptance: bool = True
    # СМС с предложением после приёмки (только тем, кто дал согласие на рекламные сообщения).
    sms_after_acceptance: bool = True
    # Ссылка на подборку в дизайн-проекте: можно собрать комплект ещё до ремонта.
    offer_in_design: bool = True
    # Кнопка «Передать менеджеру»: весь комплект заказывает менеджер (путь «Люкс»).
    manager_order: bool = True
    # Картинки комнат с мебелью: сколько можно заказать на один объект (администратор — без лимита).
    renders_per_object: int = Field(default=6, ge=0, le=50)
    # Коэффициенты цены уровней к «Базовому».
    tier_factors: dict[str, float] = Field(default_factory=lambda: dict(DEFAULT_TIER_FACTORS))

    @field_validator("tier_factors")
    @classmethod
    def _factors(cls, v: dict[str, float]) -> dict[str, float]:
        out = dict(DEFAULT_TIER_FACTORS)
        for k, f in v.items():
            if k not in TIERS:
                raise ValueError(f"Неизвестный уровень {k!r}")
            if not 0.2 <= f <= 20:
                raise ValueError("Коэффициент уровня — от 0,2 до 20")
            out[k] = round(float(f), 2)
        return out


async def load(db: AsyncSession) -> MoveinConfig:
    row = await db.get(SiteSetting, SETTING_KEY)
    if row and row.value:
        try:
            return MoveinConfig.model_validate(row.value)
        except ValueError:
            pass
    return MoveinConfig()


async def save(db: AsyncSession, cfg: MoveinConfig) -> None:
    value = cfg.model_dump(mode="json")
    row = await db.get(SiteSetting, SETTING_KEY)
    if row is None:
        db.add(SiteSetting(key=SETTING_KEY, value=value))
    else:
        row.value = value
