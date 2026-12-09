"""Что входит в тариф по дизайну: варианты дизайна, картинки комнат и ролики.

* Вариант дизайна — стиль, в котором нарисована хотя бы одна картинка. Правки отделки внутри
  стиля вариант не тратят — тратят только картинки.
* Картинка — каждая нарисованная комната (перерисовка после правок тоже считается).
  Неудачные (нейросеть не нарисовала) не считаются.
* Ролик — каждый заказанный в контент-заводе ролик по дизайну, кроме неудачных.
* Правка — раунд «написал Мире, что поменять, — нейросеть перерисовала вариант». Картинки
  правки лимит картинок не тратят.

Сверх тарифа клиент докупает пакеты дизайна (``design_packs``): после оплаты их варианты,
картинки, правки и ролики прибавляются к тарифу. Состав и цены пакетов — в той же настройке.

Лимиты задаёт администратор: админка → «Дизайн и контент», по каждому тарифу. Там же
выключатель: выключено — лимиты не проверяются и клиенту не показываются (остаётся только
общий потолок расхода из админки «Нейросети»).

Объект без тарифа сервиса работает по модели «Под ключ»: для него строки ``turnkey`` и
``turnkey_lux`` (пакет «Люкс»).
"""

import uuid
from datetime import datetime

from pydantic import BaseModel, Field
from sqlalchemy import distinct, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.problems import Problem
from app.models import (
    DesignPack,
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
    # Раунды правок через Миру: написал, что поменять, — вариант перерисован.
    revisions: int = Field(default=0, ge=0, le=50)


# По умолчанию. Картинка — одна комната, в квартире обычно 4–6 помещений, значит один вариант
# целиком — около 5–6 картинок. «Проект + Контроль» (дизайн — главное в тарифе): 3 стиля и
# перерисовки после правок — 30 картинок, это же месячный потолок на объект в «Нейросетях».
# В «Контроле» дизайна в тарифе нет — один вариант на пробу, чтобы клиент увидел, как это
# выглядит. Ролики делает контент-завод из картинок, поэтому их немного.
# Правки: в тарифах, где дизайн главное, — 2–3 раунда, чтобы довести один вариант до финала;
# где дизайна нет («Контроль», «Старт», «Свой объект») — 0, правки докупаются пакетом.
DEFAULTS: dict[str, dict[str, int]] = {
    "control": {"variants": 1, "images": 6, "videos": 0, "revisions": 0},
    "project": {"variants": 3, "images": 30, "videos": 2, "revisions": 2},
    "start": {"variants": 1, "images": 6, "videos": 0, "revisions": 0},
    "standard": {"variants": 2, "images": 15, "videos": 1, "revisions": 1},
    "lux": {"variants": 5, "images": 60, "videos": 3, "revisions": 3},
    "builder": {"variants": 1, "images": 6, "videos": 0, "revisions": 0},
    "turnkey": {"variants": 3, "images": 30, "videos": 2, "revisions": 2},
    "turnkey_lux": {"variants": 5, "images": 60, "videos": 3, "revisions": 3},
}


class Pack(BaseModel):
    """Пакет дизайна, который клиент докупает к тарифу. Цена — в рублях."""

    key: str = Field(pattern=r"^[a-z0-9_]{1,20}$")
    title: str = Field(min_length=1, max_length=60)
    about: str = Field(default="", max_length=300)
    price_rub: int = Field(ge=1, le=1_000_000)
    variants: int = Field(default=0, ge=0, le=20)
    images: int = Field(default=0, ge=0, le=300)
    revisions: int = Field(default=0, ge=0, le=20)
    videos: int = Field(default=0, ge=0, le=10)
    on: bool = True


# Себестоимость: картинка ≈ 25–30 ₽ (gpt-image через туннель), правка — перерисовка 5–6 комнат
# ≈ 180 ₽. «Базовый» ≈ 700 ₽ себестоимости, «Расширенный» ≈ 2 000 ₽ (с роликом). Цены ниже
# ИИ-дизайн-проекта (от 24 900 ₽) и тарифа «Проект + Контроль», чтобы пакет был доплатой
# «ещё немного», а не заменой тарифа (модель 09).
DEFAULT_PACKS: list[dict[str, object]] = [
    {
        "key": "basic",
        "title": "Дизайн Базовый",
        "about": "Ещё один стиль на выбор и две правки, чтобы довести вариант до финала.",
        "price_rub": 4900,
        "variants": 1,
        "images": 10,
        "revisions": 2,
        "videos": 0,
    },
    {
        "key": "extended",
        "title": "Дизайн Расширенный",
        "about": "Три стиля на сравнение, три правки и видео-визуализация готового проекта.",
        "price_rub": 12900,
        "variants": 3,
        "images": 30,
        "revisions": 3,
        "videos": 1,
    },
    {
        "key": "revision",
        "title": "Ещё одна правка",
        "about": "Если правок не хватило: Мира перерисует выбранный вариант ещё раз.",
        "price_rub": 990,
        "variants": 0,
        "images": 0,
        "revisions": 1,
        "videos": 0,
    },
]


class QuotaConfig(BaseModel):
    # Лимиты по тарифу: проверять и показывать клиенту.
    on: bool = True
    # Собирать непринятые варианты (с согласия клиента) в библиотеку контента.
    library_on: bool = True
    tariffs: dict[str, Limits]
    # Пакеты дизайна: клиент докупает варианты, картинки, правки (админка → «Функции»).
    packs_on: bool = True
    # Правки через Миру и кнопка «Утвердить дизайн» (админка → «Функции»).
    revisions_on: bool = True
    packs: list[Pack] = Field(default_factory=lambda: [Pack(**p) for p in DEFAULT_PACKS])


def _default() -> QuotaConfig:
    return QuotaConfig(tariffs={k: Limits(**v) for k, v in DEFAULTS.items()})


async def load(db: AsyncSession) -> QuotaConfig:
    row = await db.get(SiteSetting, KEY)
    raw = dict(row.value) if row is not None and isinstance(row.value, dict) else {}
    base = _default()
    # Новые тарифы и новые поля (правки), которых не было в сохранённой настройке, —
    # со значениями по умолчанию.
    saved = raw.get("tariffs") if isinstance(raw.get("tariffs"), dict) else {}
    raw["tariffs"] = {
        k: {**DEFAULTS[k], **(saved.get(k) if isinstance(saved.get(k), dict) else {})}
        for k in TARIFF_KEYS
    }
    try:
        return QuotaConfig.model_validate({**base.model_dump(), **raw})
    except ValueError:
        return base


def pack(cfg: QuotaConfig, key: str) -> Pack | None:
    return next((p for p in cfg.packs if p.key == key), None)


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
    revisions: int = 0
    styles: list[str] = []


async def used(db: AsyncSession, project_id: uuid.UUID | None) -> Used:
    if project_id is None:
        return Used()
    live = (DesignRender.project_id == project_id, DesignRender.status != "failed")
    # Картинки правок тратят правку, а не картинки.
    images = (
        await db.execute(
            select(func.count(DesignRender.id)).where(*live, DesignRender.revision_id.is_(None))
        )
    ).scalar_one()
    # Правка считается, если хоть одна её картинка не сорвалась.
    revisions = (
        await db.execute(
            select(func.count(distinct(DesignRender.revision_id))).where(
                *live, DesignRender.revision_id.is_not(None)
            )
        )
    ).scalar_one()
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
        revisions=int(revisions),
        styles=sorted(x for x in styles if x),
    )


async def bought_limits(db: AsyncSession, object_id: uuid.UUID) -> Limits:
    """Что добавили оплаченные пакеты дизайна объекта."""
    row = (
        await db.execute(
            select(
                func.coalesce(func.sum(DesignPack.variants), 0),
                func.coalesce(func.sum(DesignPack.images), 0),
                func.coalesce(func.sum(DesignPack.videos), 0),
                func.coalesce(func.sum(DesignPack.revisions), 0),
            ).where(DesignPack.object_id == object_id, DesignPack.status == "paid")
        )
    ).one()
    return Limits(
        variants=min(int(row[0]), 50),
        images=min(int(row[1]), 1000),
        videos=min(int(row[2]), 50),
        revisions=min(int(row[3]), 50),
    )


def plus(a: Limits, b: Limits) -> Limits:
    return Limits(
        variants=min(a.variants + b.variants, 50),
        images=min(a.images + b.images, 1000),
        videos=min(a.videos + b.videos, 50),
        revisions=min(a.revisions + b.revisions, 50),
    )


class PackOut(BaseModel):
    key: str
    title: str
    about: str
    price_rub: int
    variants: int
    images: int
    revisions: int
    videos: int


class BoughtOut(BaseModel):
    id: uuid.UUID
    title: str
    status: str
    price_minor: int
    created_at: datetime


class QuotaOut(BaseModel):
    on: bool
    tariff: str
    tariff_title: str
    # Всего с пакетами; extra — сколько из этого добавили оплаченные пакеты.
    limits: Limits
    extra: Limits = Limits(variants=0, images=0, videos=0)
    used: Used
    left: Limits
    # Пакеты дизайна (что можно докупить) и правки через Миру.
    packs_on: bool = False
    packs: list[PackOut] = []
    bought: list[BoughtOut] = []
    revisions_on: bool = False
    finalized_at: datetime | None = None
    # Согласие текущего пользователя на непринятые варианты в наших роликах (только заказчику).
    library_on: bool = False
    can_consent: bool = False
    consent: bool = False


async def for_object(
    db: AsyncSession, obj: RepairObject, project: DesignProject | None
) -> tuple[QuotaConfig, str, Limits, Used]:
    """Настройка, тариф, лимиты (тариф + оплаченные пакеты) и что уже использовано."""
    cfg = await load(db)
    tariff = await tariff_of(db, obj)
    limits = cfg.tariffs[tariff]
    # Купленное остаётся купленным и при выключенных пакетах.
    limits = plus(limits, await bought_limits(db, obj.id))
    return cfg, tariff, limits, await used(db, project.id if project else None)


def left(limits: Limits, u: Used) -> Limits:
    return Limits(
        variants=max(limits.variants - u.variants, 0),
        images=max(limits.images - u.images, 0),
        videos=max(limits.videos - u.videos, 0),
        revisions=max(limits.revisions - u.revisions, 0),
    )


def _more(tariff: str, cfg: QuotaConfig | None = None) -> str:
    if cfg is not None and cfg.packs_on and any(p.on for p in cfg.packs):
        return " Можно докупить пакет дизайна — кнопка «Пакеты дизайна» на этой странице."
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
            f"все уже нарисованы. Можно вернуться к нарисованному стилю." + _more(tariff, cfg),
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
            + _more(tariff, cfg),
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
            f"В тариф «{TITLES[tariff]}» {what}." + _more(tariff, cfg),
        )
