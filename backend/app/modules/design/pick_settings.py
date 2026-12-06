"""Выключатели подбора отделки. Администратор включает и выключает их в админке → «Функции».

* approval — заказчик утверждает каждую позицию отделки (счётчик «утверждено N из M»).
* door_kit — двери комплектом: ширина проёма, открывание, доборы; в смету идут коробка,
  наличники и фурнитура, если их нет в комплекте двери.

Выключенная функция пропадает с экрана, а её запросы отвечают 409 feature-off.
Карточка товара с фото, характеристиками и вариантами на замену есть всегда — это основа подбора.
"""

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.problems import Problem
from app.models import SiteSetting

KEY = "design_pick"
DEFAULTS: dict[str, bool] = {"approval": True, "door_kit": True}
TITLES = {
    "approval": "Утверждение отделки заказчиком",
    "door_kit": "Двери комплектом: размер, открывание, коробка, наличники, фурнитура",
}


async def load(db: AsyncSession) -> dict[str, bool]:
    row = await db.get(SiteSetting, KEY)
    value = row.value if row is not None and isinstance(row.value, dict) else {}
    return {k: bool(value.get(k, v)) for k, v in DEFAULTS.items()}


async def save(db: AsyncSession, patch: dict[str, bool]) -> dict[str, bool]:
    value = {**await load(db), **{k: bool(v) for k, v in patch.items() if k in DEFAULTS}}
    row = await db.get(SiteSetting, KEY)
    if row is None:
        db.add(SiteSetting(key=KEY, value=value))
    else:
        row.value = value
    return value


async def require(db: AsyncSession, feature: str) -> None:
    if not (await load(db))[feature]:
        raise Problem(409, "feature-off", f"Функция выключена: {TITLES[feature].split(':')[0]}")
