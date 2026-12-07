"""Что входит в тариф по дизайну: варианты дизайна, картинки комнат и ролики.

* Вариант дизайна — стиль, в котором нарисована хотя бы одна картинка. Правки отделки внутри
  стиля вариант не тратят — тратят только картинки.
* Картинка — каждая нарисованная комната (перерисовка после правок тоже считается).
  Неудачные (нейросеть не нарисовала) не считаются.
* Ролик — каждый заказанный в контент-заводе ролик по дизайну, кроме неудачных.

Лимиты задаёт администратор: админка → «Дизайн и контент», по каждому тарифу. Там же
выключатель: выключено — лимиты не проверяются и клиенту не показываются (остаётся только
общий потолок расхода из админки «Нейросети»).

Объект без тарифа сервиса работает по модели «Под ключ»: для него строки ``turnkey`` и
``turnkey_lux`` (пакет «Люкс»).
"""

import uuid

from pydantic import BaseModel, Field
from sqlalchemy import distinct, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.problems import Problem
from app.models import (
    DesignProject,
    DesignRender,
    DesignVideo,
    RepairObject,
    SiteSetting,
    SupervisionPlan,
)

KEY = "design_quota"

# Порядок показа в админке и на сайте.
TARIFF_KEYS: tuple[str, ...] = (
    "control",
    "project",
    "start",
    "standard",
    "lux",
    "builder",
    "turnkey",
    "turnkey_lux",
)
TITLES: dict[str, str] = {
    "control": "Контроль",
    "project": "Проект + Контроль",
    "start": "Надзор «Старт»",
    "standard": "Надзор «Стандарт»",
    "lux": "Надзор «Люкс»",
    "builder": "Свой объект (строитель)",
    "turnkey": "Под ключ",
    "turnkey_lux": "Под ключ «Люкс»",
}


class Limits(BaseModel):
    variants: int = Field(ge=0, le=50)
    images: int = Field(ge=0, le=1000)
    videos: int = Field(ge=0, le=50)


# По умолчанию. Картинка — одна комната, в квартире обычно 4–6 помещений, значит один вариант
# целиком — около 5–6 картинок. «Проект + Контроль» (дизайн — главное в тарифе): 3 стиля и
# перерисовки после правок — 30 картинок, это же месячный потолок на объект в «Нейросетях».
# В «Контроле» дизайна в тарифе нет — один вариант на пробу, чтобы клиент увидел, как это
# выглядит. Ролики делает контент-завод из картинок, поэтому их немного.
DEFAULTS: dict[str, dict[str, int]] = {
    "control": {"variants": 1, "images": 6, "videos": 0},
    "project": {"variants": 3, "images": 30, "videos": 2},
    "start": {"variants": 1, "images": 6, "videos": 0},
    "standard": {"variants": 2, "images": 15, "videos": 1},
    "lux": {"variants": 5, "images": 60, "videos": 3},
    "builder": {"variants": 1, "images": 6, "videos": 0},
    "turnkey": {"variants": 3, "images": 30, "videos": 2},
    "turnkey_lux": {"variants": 5, "images": 60, "videos": 3},
}


class QuotaConfig(BaseModel):
    # Лимиты по тарифу: проверять и показывать клиенту.
    on: bool = True
    # Собирать непринятые варианты (с согласия клиента) в библиотеку контента.
    library_on: bool = True
    tariffs: dict[str, Limits]


def _default() -> QuotaConfig:
    return QuotaConfig(tariffs={k: Limits(**v) for k, v in DEFAULTS.items()})


async def load(db: AsyncSession) -> QuotaConfig:
    row = await db.get(SiteSetting, KEY)
    raw = row.value if row is not None and isinstance(row.value, dict) else {}
    base = _default()
    try:
        cfg = QuotaConfig.model_validate({**base.model_dump(), **raw})
    except ValueError:
        return base
    # Новые тарифы, которых не было в сохранённой настройке, — со значениями по умолчанию.
    tariffs = {k: cfg.tariffs.get(k) or base.tariffs[k] for k in TARIFF_KEYS}
    return cfg.model_copy(update={"tariffs": tariffs})


async def save(db: AsyncSession, cfg: QuotaConfig) -> QuotaConfig:
    value = cfg.model_dump()
    value["tariffs"] = {k: v for k, v in value["tariffs"].items() if k in TARIFF_KEYS}
    row = await db.get(SiteSetting, KEY)
    if row is None:
        db.add(SiteSetting(key=KEY, value=value))
    else:
        row.value = value
    await db.flush()
    return await load(db)


async def tariff_of(db: AsyncSession, obj: RepairObject) -> str:
    plan = (
        await db.execute(
            select(SupervisionPlan.tariff).where(
                SupervisionPlan.object_id == obj.id, SupervisionPlan.status != "cancelled"
            )
        )
    ).scalar_one_or_none()
    if plan in TARIFF_KEYS:
        return str(plan)
    return "turnkey_lux" if obj.package == "lux" else "turnkey"


class Used(BaseModel):
    variants: int = 0
    images: int = 0
    videos: int = 0
    styles: list[str] = []


async def used(db: AsyncSession, project_id: uuid.UUID | None) -> Used:
    if project_id is None:
        return Used()
    live = (DesignRender.project_id == project_id, DesignRender.status != "failed")
    images = (await db.execute(select(func.count(DesignRender.id)).where(*live))).scalar_one()
    styles = (
        (
            await db.execute(
                select(distinct(DesignRender.style)).where(*live, DesignRender.style.is_not(None))
            )
        )
        .scalars()
        .all()
    )
    videos = (
        await db.execute(
            select(func.count(DesignVideo.id)).where(
                DesignVideo.project_id == project_id, DesignVideo.status != "failed"
            )
        )
    ).scalar_one()
    return Used(
        variants=len(styles),
        images=int(images),
        videos=int(videos),
        styles=sorted(x for x in styles if x),
    )


class QuotaOut(BaseModel):
    on: bool
    tariff: str
    tariff_title: str
    limits: Limits
    used: Used
    left: Limits
    # Согласие текущего пользователя на непринятые варианты в наших роликах (только заказчику).
    library_on: bool = False
    can_consent: bool = False
    consent: bool = False


async def for_object(
    db: AsyncSession, obj: RepairObject, project: DesignProject | None
) -> tuple[QuotaConfig, str, Limits, Used]:
    cfg = await load(db)
    tariff = await tariff_of(db, obj)
    return cfg, tariff, cfg.tariffs[tariff], await used(db, project.id if project else None)


def left(limits: Limits, u: Used) -> Limits:
    return Limits(
        variants=max(limits.variants - u.variants, 0),
        images=max(limits.images - u.images, 0),
        videos=max(limits.videos - u.videos, 0),
    )


def _more(tariff: str) -> str:
    if tariff in ("control", "start", "builder"):
        return " Больше вариантов — в тарифе «Проект + Контроль» или по запросу куратору."
    return " Нужно больше — напишите куратору."


async def check_renders(db: AsyncSession, obj: RepairObject, p: DesignProject, want: int) -> None:
    """Можно ли нарисовать ещё want картинок в текущем стиле проекта. Иначе — ошибка 429
    с понятным текстом, сколько осталось."""
    cfg, tariff, limits, u = await for_object(db, obj, p)
    if not cfg.on or want <= 0:
        return
    if p.style not in u.styles and u.variants >= limits.variants:
        raise Problem(
            429,
            "design-variants-limit",
            "Варианты дизайна по тарифу закончились",
            f"В тариф «{TITLES[tariff]}» входит вариантов дизайна: {limits.variants}, "
            f"все уже нарисованы. Можно вернуться к нарисованному стилю." + _more(tariff),
        )
    if u.images + want > limits.images:
        rest = max(limits.images - u.images, 0)
        hint = " Нарисуйте по одной комнате." if 0 < rest < want else ""
        raise Problem(
            429,
            "design-images-limit",
            "Картинки по тарифу закончились" if rest == 0 else "Не хватает картинок по тарифу",
            f"В тариф «{TITLES[tariff]}» входит картинок: {limits.images}, осталось {rest}."
            + hint
            + _more(tariff),
        )


async def check_video(db: AsyncSession, obj: RepairObject, p: DesignProject) -> None:
    cfg, tariff, limits, u = await for_object(db, obj, p)
    if not cfg.on:
        return
    if u.videos >= limits.videos:
        what = (
            "ролики не входят"
            if limits.videos == 0
            else f"входит роликов: {limits.videos}, все уже заказаны"
        )
        raise Problem(
            429,
            "design-videos-limit",
            "Ролики по тарифу закончились" if limits.videos else "Ролик не входит в тариф",
            f"В тариф «{TITLES[tariff]}» {what}." + _more(tariff),
        )
