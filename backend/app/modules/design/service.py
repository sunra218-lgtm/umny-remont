"""Расчёты умного дизайна: комнаты по плану, подбор отделки под стиль, смета-оценка."""

import math
import re
import uuid
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.money import line_total_kop
from app.domain.design import (
    DOOR_DEFAULT_WIDTH,
    DOOR_KIT,
    DOOR_SIDES,
    DOOR_WIDTHS,
    ESTIMATE_SPREAD,
    KIND_RULES,
    KIND_WORKS,
    ROOM_SLOTS,
    ROOM_TYPES,
    ROUGH_MATERIALS,
    ROUGH_WORKS,
    SECURITY_SYSTEMS,
    SLOTS,
    STARTER_MATERIALS,
    STARTER_SPECS,
    WET,
)
from app.models import DesignMaterial, DesignProject, Organization
from app.modules.catalog.pricelists import norm, org_name, org_prices, platform_prices
from app.modules.design import pick_settings

DEFAULT_HEIGHT = 2.7
DOOR_AREA = 1.7
WINDOW_AREA = 2.0
DOOR_WIDTH = 0.9


class Room(BaseModel):
    key: str = Field(min_length=1, max_length=20, pattern=r"^[a-z0-9_-]+$")
    name: str = Field(min_length=1, max_length=60)
    type: str
    area: float = Field(gt=0, le=500)
    height: float = Field(default=DEFAULT_HEIGHT, ge=2.0, le=6.0)
    perimeter: float | None = Field(default=None, gt=0, le=500)
    doors: int = Field(default=1, ge=0, le=6)
    windows: int = Field(default=1, ge=0, le=10)

    @field_validator("type")
    @classmethod
    def _type(cls, v: str) -> str:
        if v not in ROOM_TYPES:
            raise ValueError("Неизвестный тип комнаты")
        return v

    def perim(self) -> float:
        # Без промера считаем комнату прямоугольником 1:1,3.
        if self.perimeter:
            return self.perimeter
        side = math.sqrt(self.area / 1.3)
        return round(2 * (side + side * 1.3), 2)

    def wall_area(self) -> float:
        gross = self.perim() * self.height
        return round(max(0.0, gross - self.doors * DOOR_AREA - self.windows * WINDOW_AREA), 2)


# ---------- комнаты ----------


def suggest_rooms(total_area: float | None, rooms_count: int = 2) -> list[Room]:
    """Заготовка комнат по площади квартиры, если план не прочитан: заказчик поправит."""
    total = total_area or 45.0
    bath = max(3.5, round(total * 0.07, 1))
    kitchen = max(7.0, round(total * 0.17, 1))
    hall = max(4.0, round(total * 0.12, 1))
    rest = max(10.0, total - bath - kitchen - hall)
    n = max(1, rooms_count)
    out = [
        Room(
            key="r1",
            name="Гостиная" if n > 1 else "Комната",
            type="living",
            area=round(rest / n * 1.15 if n > 1 else rest, 1),
        ),
    ]
    for i in range(1, n):
        out.append(
            Room(
                key=f"r{i + 1}",
                name="Спальня" if i == 1 else f"Комната {i + 1}",
                type="bedroom" if i == 1 else "kids",
                area=round((rest - out[0].area) / (n - 1), 1),
            )
        )
    out += [
        Room(key="kitchen", name="Кухня", type="kitchen", area=kitchen),
        Room(key="bath", name="Санузел", type="bathroom", area=bath, windows=0),
        Room(key="hall", name="Прихожая", type="hallway", area=hall, windows=0, doors=0),
    ]
    return out


# Строки экспликации БТИ: «1  Кухня  9,8» или «Жилая комната … 17.2».
ROOM_WORDS: list[tuple[str, str, str]] = [
    (r"кухн", "kitchen", "Кухня"),
    (r"сануз|с/у|ванн|туалет|уборн", "bathroom", "Санузел"),
    (r"коридор|прихож|холл", "hallway", "Прихожая"),
    (r"балкон|лоджи", "balcony", "Балкон"),
    (r"жил|комнат|спальн|гостин", "living", "Комната"),
]
AREA_RE = re.compile(r"(\d{1,3}[,.]\d{1,2})")
# Итоговые строки экспликации — не помещения.
TOTAL_RE = re.compile(r"итого|всего|общая|жилая площадь|площадь квартиры")


def parse_explication(text: str) -> list[Room]:
    """Достаёт помещения и площади из распознанного текста плана БТИ."""
    rooms: list[Room] = []
    counts: dict[str, int] = {}
    for line in text.splitlines():
        low = line.lower()
        if TOTAL_RE.search(low):
            continue
        match = next(((t, n) for pat, t, n in ROOM_WORDS if re.search(pat, low)), None)
        if match is None:
            continue
        areas = [float(a.replace(",", ".")) for a in AREA_RE.findall(line)]
        areas = [a for a in areas if 1.0 <= a <= 200]
        if not areas:
            continue
        rtype, name = match
        counts[rtype] = counts.get(rtype, 0) + 1
        k = counts[rtype]
        if rtype == "living":
            rtype = "living" if k == 1 else "bedroom"
            name = "Гостиная" if k == 1 else ("Спальня" if k == 2 else f"Комната {k}")
        elif k > 1:
            name = f"{name} {k}"
        rooms.append(
            Room(
                key=f"{rtype[:4]}{k}",
                name=name,
                type=rtype,
                area=areas[-1],
                windows=0 if rtype in ("bathroom", "hallway") else 1,
                doors=0 if rtype in ("hallway", "balcony") else 1,
            )
        )
    return rooms[:20]


# ---------- подбор отделки ----------


async def active_materials(db: AsyncSession) -> list[DesignMaterial]:
    return list(
        (
            await db.execute(
                select(DesignMaterial)
                .where(DesignMaterial.is_active.is_(True))
                .order_by(DesignMaterial.price_kop)
            )
        ).scalars()
    )


def candidates(
    materials: list[DesignMaterial], room_type: str, slot: str, style: str | None = None
) -> list[DesignMaterial]:
    kinds = ROOM_SLOTS.get(room_type, {}).get(slot, [])
    out = [m for m in materials if m.kind in kinds]
    if style:
        out = [m for m in out if style in m.styles]
    # Порядок видов задаёт приоритет (на кухне — сначала керамогранит).
    return sorted(out, key=lambda m: (kinds.index(m.kind), m.price_kop))


def _shade(m: DesignMaterial) -> str:
    """Цвет отделки: название в кавычках («Белая дымка»), иначе код цвета и название."""
    named = re.search(r"«([^»]+)»", m.title)
    return named.group(1).lower() if named else f"{m.color}|{m.title}".lower()


def pick(
    materials: list[DesignMaterial], room_type: str, slot: str, style: str, salt: int = 0
) -> DesignMaterial | None:
    """Материал под стиль; в разных комнатах стараемся не повторять одну краску."""
    styled = candidates(materials, room_type, slot, style)
    pool = styled or candidates(materials, room_type, slot)
    # Что есть в наличии — в первую очередь.
    pool = [m for m in pool if m.in_stock] or pool
    if not pool:
        return None
    if slot == "walls" and len(pool) > 1:
        # Разнообразим по цвету, а не по товару: одна и та же «Белая дымка» от двух продавцов
        # давала в корзине две разные краски одного цвета. Для цвета берём самую дешёвую.
        by_color: dict[str, DesignMaterial] = {}
        for m in pool:
            by_color.setdefault(_shade(m), m)
        colors = list(by_color.values())
        return colors[salt % len(colors)]
    return pool[0]


def auto_select(
    project: DesignProject, rooms: list[Room], materials: list[DesignMaterial]
) -> dict[str, dict[str, str]]:
    out: dict[str, dict[str, str]] = {}
    for i, room in enumerate(rooms):
        keep = set(project.pinned.get(room.key, []))
        current = project.selections.get(room.key, {})
        sel: dict[str, str] = {}
        for slot in ROOM_SLOTS[room.type]:
            if slot in keep and slot in current:
                sel[slot] = current[slot]
                continue
            m = pick(materials, room.type, slot, project.style, salt=i)
            if m is not None:
                sel[slot] = str(m.id)
        out[room.key] = sel
    return out


# ---------- двери ----------


def door_widths(m: DesignMaterial) -> list[int]:
    """Ширины полотна, см, которые продаёт магазин. Пусто — размер не указан."""
    texts = [v for k, v in (m.specs or {}).items() if "ширин" in k.lower()]
    found: set[int] = set()
    for t in texts or [m.title]:
        for raw in re.findall(r"\d{2,3}", t):
            n = int(raw)
            cm = n // 10 if n >= 400 else n  # 800 мм → 80 см
            if not texts and n < 400:
                continue  # в названии верим только миллиметрам: «800 мм»
            if cm in DOOR_WIDTHS:
                found.add(cm)
    return sorted(found)


def door_kit_included(m: DesignMaterial) -> list[str]:
    """Что уже есть в комплекте двери: коробка, наличники, фурнитура, доборы."""
    specs = m.specs or {}
    kit = [v for k, v in specs.items() if k.lower().startswith(("комплект", "в комплект"))]
    text = " ".join([m.title, *kit]).lower()
    out = []
    for key, _title, _unit, _rub, words in DOOR_KIT:
        for w in words:
            if re.search(rf"(?<!без )\b{w}", text) and not re.search(rf"без\s+{w}", text):
                out.append(key)
                break
    return out


def door_opts(project: DesignProject, room: Room) -> dict[str, Any]:
    """Параметры двери в комнате; пока заказчик не выбрал — типовые."""
    saved = (project.door_opts or {}).get(room.key, {})
    width = saved.get("width")
    return {
        "width": width if width in DOOR_WIDTHS else DOOR_DEFAULT_WIDTH.get(room.type, 80),
        "side": saved.get("side") if saved.get("side") in DOOR_SIDES else None,
        "extension": bool(saved.get("extension", False)),
        "set": bool(saved),
    }


def approved_slots(project: DesignProject) -> dict[str, list[str]]:
    """Что утверждено сейчас: утверждение действует, пока в позиции тот же товар."""
    out: dict[str, list[str]] = {}
    for room, ok in (project.approved or {}).items():
        sel = project.selections.get(room, {})
        slots = [slot for slot, mid in ok.items() if sel.get(slot) == mid]
        if slots:
            out[room] = sorted(slots)
    return out


# ---------- оценка стоимости ----------


class Line(BaseModel):
    group: str  # finish | rough | security
    kind: str  # material | work
    room: str | None
    title: str
    # Какой позиции дизайна принадлежит строка — для карточки товара у заказчика.
    room_key: str | None = None
    slot: str | None = None
    qty: float
    unit: str
    packs: int | None = None
    pack_title: str | None = None
    unit_price_kop: int
    total_kop: int
    # Откуда цена работы: brigade — прайс бригады, platform — справочник, default — ориентир.
    price_source: str = "default"
    # Для чистовых материалов: позиция каталога, артикул и магазин — по ним собирается корзина.
    material_id: str | None = None
    sku: str | None = None
    store: str | None = None
    billed_qty: float | None = None  # сколько покупаем целыми упаковками


class Estimate(BaseModel):
    lines: list[Line]
    materials_kop: int
    works_kop: int
    total_kop: int
    low_kop: int
    high_kop: int
    floor_area: float
    wall_area: float
    pricing_org_id: uuid.UUID | None = None
    pricing_org_name: str | None = None
    works_by_brigade: int = 0  # сколько строк работ посчитано по прайсу бригады
    works_total: int = 0
    warnings: list[str] = Field(default_factory=list)
    security_kop: int = 0  # сколько из итога — системы безопасности


def basis_qty(room: Room, basis: str) -> float:
    return {
        "floor": room.area,
        "ceiling": room.area,
        "walls": room.wall_area(),
        "perimeter": max(0.0, room.perim() - room.doors * DOOR_WIDTH),
        "doors": float(room.doors),
        "spots": float(max(1, math.ceil(room.area / 4))),
        "room": 1.0,
    }[basis]


def _r(x: float) -> float:
    return round(x, 2)


def _line(qty: float, price_kop: int) -> int:
    """Сумма строки так же, как в смете: по количеству с точностью до сотых."""
    return line_total_kop(Decimal(str(_r(qty))), price_kop)


class _Prices:
    """Цена работы: прайс бригады → справочник платформы → ориентир по умолчанию."""

    def __init__(self, brigade: dict[str, int], platform: dict[str, int]) -> None:
        self.brigade, self.platform = brigade, platform

    def work(self, title: str, default_rub: int) -> tuple[int, str]:
        key = norm(title)
        if key in self.brigade:
            return self.brigade[key], "brigade"
        if key in self.platform:
            return self.platform[key], "platform"
        return default_rub * 100, "default"

    def material(self, title: str, default_rub: int) -> tuple[int, str]:
        key = norm(title)
        if key in self.platform:
            return self.platform[key], "platform"
        return default_rub * 100, "default"


async def estimate(
    db: AsyncSession, project: DesignProject, org_id: uuid.UUID | None = None
) -> Estimate:
    """Оценка по дизайну. Работы — по прайсу бригады org_id (если задан), иначе по справочнику."""
    rooms = [Room(**r) for r in project.rooms]
    ids = [uuid.UUID(mid) for sel in project.selections.values() for mid in sel.values()]
    mats = (
        {
            str(m.id): m
            for m in (
                await db.execute(select(DesignMaterial).where(DesignMaterial.id.in_(ids)))
            ).scalars()
        }
        if ids
        else {}
    )
    prices = _Prices(await org_prices(db, org_id), await platform_prices(db))
    door_kit_on = (await pick_settings.load(db))["door_kit"]
    org = await db.get(Organization, org_id) if org_id else None
    lines: list[Line] = []
    warnings: list[str] = []
    tile_area = 0.0
    for room in rooms:
        for slot, mid in project.selections.get(room.key, {}).items():
            m = mats.get(mid)
            if m is None:
                continue
            if not m.is_active:
                warnings.append(
                    f"{room.name}, {SLOTS[slot].lower()}: «{m.title}» больше не продаётся — "
                    "выберите замену"
                )
                continue
            if not m.in_stock:
                warnings.append(
                    f"{room.name}, {SLOTS[slot].lower()}: «{m.title}» сейчас нет в наличии"
                )
            rule = KIND_RULES[m.kind]
            base = basis_qty(room, rule["basis"])
            if base <= 0:
                continue
            if m.kind in ("porcelain", "wall_tile"):
                tile_area += base
            qty = base * m.rate * (1 + rule["waste"])
            packs = math.ceil(qty / m.pack_size - 1e-9) if m.pack_size else None
            # Платим за целые упаковки.
            billed = packs * m.pack_size if packs else qty
            title = f"{SLOTS[slot]}: {m.title}"
            opts = door_opts(project, room) if m.kind == "door" and door_kit_on else None
            if opts:
                title += f", {opts['width']} см"
                if opts["side"]:
                    title += f", {DOOR_SIDES[opts['side']]}"
            lines.append(
                Line(
                    group="finish",
                    kind="material",
                    room=room.name,
                    room_key=room.key,
                    slot=slot,
                    title=title,
                    qty=_r(qty),
                    unit=m.unit,
                    packs=packs,
                    pack_title=m.pack_title,
                    unit_price_kop=m.price_kop,
                    total_kop=_line(billed, m.price_kop),
                    price_source="store" if m.source != "platform" else "platform",
                    material_id=str(m.id),
                    sku=m.sku,
                    store=m.store_title,
                    billed_qty=_r(billed),
                )
            )
            if opts:
                lines += _door_kit(room, slot, m, opts, base, prices)
            for title, unit, default_rub in KIND_WORKS[m.kind]:
                price, source = prices.work(title, default_rub)
                lines.append(
                    Line(
                        group="finish",
                        kind="work",
                        room=room.name,
                        room_key=room.key,
                        slot=slot,
                        title=title,
                        qty=_r(base),
                        unit=unit,
                        unit_price_kop=price,
                        total_kop=_line(base, price),
                        price_source=source,
                    )
                )
    floor = sum(r.area for r in rooms)
    walls = sum(r.wall_area() for r in rooms)
    bases = {
        "floor": floor,
        "walls_dry": sum(r.wall_area() for r in rooms if r.type not in WET),
        "flat": 1.0 if rooms else 0.0,
        "wet": float(sum(1 for r in rooms if r.type in WET)),
        "wet_floor": sum(r.area + 0.2 * r.perim() for r in rooms if r.type in WET),
        "tile": tile_area,
    }
    for title, unit, default_rub, basis, k in ROUGH_WORKS:
        qty = bases[basis] * k
        if qty <= 0:
            continue
        price, source = prices.work(title, default_rub)
        lines.append(
            Line(
                group="rough",
                kind="work",
                room=None,
                title=title,
                qty=_r(qty),
                unit=unit,
                unit_price_kop=price,
                total_kop=_line(qty, price),
                price_source=source,
            )
        )
    lines += security_lines(rooms, project.security or [], prices)
    for title, unit, default_rub, basis, k in ROUGH_MATERIALS:
        qty = math.ceil(bases[basis] * k) if unit == "шт" else _r(bases[basis] * k)
        if qty <= 0:
            continue
        price, source = prices.material(title, default_rub)
        lines.append(
            Line(
                group="rough",
                kind="material",
                room=None,
                title=title,
                qty=qty,
                unit=unit,
                unit_price_kop=price,
                total_kop=_line(qty, price),
                price_source=source,
                billed_qty=float(qty),
            )
        )
    mat = sum(x.total_kop for x in lines if x.kind == "material")
    work = sum(x.total_kop for x in lines if x.kind == "work")
    total = mat + work
    return Estimate(
        lines=lines,
        materials_kop=mat,
        works_kop=work,
        total_kop=total,
        low_kop=round(total * (1 - ESTIMATE_SPREAD)),
        high_kop=round(total * (1 + ESTIMATE_SPREAD)),
        floor_area=_r(floor),
        wall_area=_r(walls),
        pricing_org_id=org.id if org else None,
        pricing_org_name=await org_name(db, org) if org else None,
        works_by_brigade=sum(1 for x in lines if x.kind == "work" and x.price_source == "brigade"),
        works_total=sum(1 for x in lines if x.kind == "work"),
        warnings=warnings,
        security_kop=sum(x.total_kop for x in lines if x.group == "security"),
    )


def _door_kit(
    room: Room, slot: str, m: DesignMaterial, opts: dict[str, Any], doors: float, prices: _Prices
) -> list[Line]:
    """К полотну — коробка, наличники и фурнитура (если их нет в комплекте), доборы по выбору."""
    have = set(door_kit_included(m))
    out = []
    for key, title, unit, default_rub, _words in DOOR_KIT:
        if key in have or (key == "extension" and not opts["extension"]):
            continue
        price, source = prices.material(title, default_rub)
        name = f"{title}, {opts['width']} см"
        out.append(
            Line(
                group="finish",
                kind="material",
                room=room.name,
                room_key=room.key,
                slot=slot,
                title=name,
                qty=_r(doors),
                unit=unit,
                unit_price_kop=price,
                total_kop=_line(doors, price),
                price_source=source,
                billed_qty=_r(doors),
            )
        )
    return out


# ---------- системы безопасности ----------


def security_bases(rooms: list[Room]) -> dict[str, float]:
    count = lambda *types: float(sum(1 for r in rooms if r.type in types))  # noqa: E731
    living = count("living", "bedroom", "kids")
    hall = max(1.0, count("hallway")) if rooms else 0.0
    return {
        "flat": 1.0 if rooms else 0.0,
        "wet": count("bathroom"),
        "kitchen": count("kitchen"),
        "rooms": living,
        "hall": hall,
        "smoke": living + hall,
        "leak": 2 * count("bathroom") + count("kitchen"),
        "motion": living + hall,
    }


def security_lines(rooms: list[Room], keys: list[str], prices: "_Prices") -> list[Line]:
    """Позиции выбранных систем безопасности. Одинаковые позиции системы складываем."""
    bases = security_bases(rooms)
    out: list[Line] = []
    for system in SECURITY_SYSTEMS:
        if system["key"] not in keys:
            continue
        merged: dict[tuple[str, str], Line] = {}
        for kind, title, unit, default_rub, basis, k in system["items"]:
            qty = bases[basis] * k
            if qty <= 0:
                continue
            if kind == "work":
                price, source = prices.work(title, default_rub)
            else:
                price, source = prices.material(title, default_rub)
            prev = merged.get((kind, title))
            if prev is not None:
                qty += prev.qty
            merged[(kind, title)] = Line(
                group="security",
                kind=kind,
                room=system["title"],
                title=title,
                qty=_r(qty),
                unit=unit,
                unit_price_kop=price,
                total_kop=_line(qty, price),
                price_source=source,
                billed_qty=_r(qty) if kind == "material" else None,
            )
        out += merged.values()
    return out


class SecurityOffer(BaseModel):
    key: str
    title: str
    about: str
    note: str
    selected: bool
    total_kop: int  # сколько система добавит к ремонту этой квартиры
    items: list[str]  # из чего состоит, коротко: «Датчик движения — 4 шт»


async def security_offer(
    db: AsyncSession, project: DesignProject, org_id: uuid.UUID | None = None
) -> list[SecurityOffer]:
    """Все системы безопасности с ценой под комнаты этой квартиры — выбранные и нет."""
    rooms = [Room(**r) for r in project.rooms]
    prices = _Prices(await org_prices(db, org_id), await platform_prices(db))
    out: list[SecurityOffer] = []
    for system in SECURITY_SYSTEMS:
        lines = security_lines(rooms, [system["key"]], prices)
        out.append(
            SecurityOffer(
                key=system["key"],
                title=system["title"],
                about=system["about"],
                note=system["note"],
                selected=system["key"] in (project.security or []),
                total_kop=sum(x.total_kop for x in lines),
                items=[f"{x.title} — {x.qty:g} {x.unit}" for x in lines if x.kind == "material"],
            )
        )
    return out


# ---------- описание для картинок и роликов ----------


def room_brief(
    project: DesignProject, room: Room, mats: dict[str, DesignMaterial]
) -> dict[str, Any]:
    sel = project.selections.get(room.key, {})
    return {
        "room": room.name,
        "type": room.type,
        "area_m2": room.area,
        "finishes": {
            slot: {
                "title": mats[mid].title,
                "color": mats[mid].color,
                "pattern": mats[mid].pattern,
                # Фото товара из каталога — образец для нейросети (если включено в админке).
                "image": mats[mid].image_url or next(iter(mats[mid].images or []), None),
            }
            for slot, mid in sel.items()
            if mid in mats
        },
    }


async def seed_specs(db: AsyncSession) -> int:
    """Карточки стартового каталога: характеристики и описание, если их ещё нет."""
    n = 0
    for m in (
        await db.execute(select(DesignMaterial).where(DesignMaterial.sku.in_(STARTER_SPECS)))
    ).scalars():
        specs, about = STARTER_SPECS[m.sku]
        if not m.specs:
            m.specs = specs
            n += 1
        if not m.description:
            m.description = about
        if not m.vendor_code:
            m.vendor_code = m.sku
    await db.commit()
    return n


async def seed_materials(db: AsyncSession) -> int:
    if await db.scalar(select(DesignMaterial.id).limit(1)):
        return await seed_specs(db) and 0
    for (
        sku,
        kind,
        title,
        brand,
        styles,
        color,
        pattern,
        unit,
        rub,
        rate,
        pack,
        pack_title,
    ) in STARTER_MATERIALS:
        db.add(
            DesignMaterial(
                id=uuid.uuid4(),
                sku=sku,
                kind=kind,
                title=title,
                brand=brand,
                styles=styles,
                color=color,
                pattern=pattern,
                unit=unit,
                price_kop=rub * 100,
                rate=rate,
                pack_size=pack,
                pack_title=pack_title,
                vendor_code=sku,
                specs=STARTER_SPECS.get(sku, ({}, ""))[0],
                description=STARTER_SPECS.get(sku, ({}, ""))[1] or None,
            )
        )
    await db.commit()
    return len(STARTER_MATERIALS)
