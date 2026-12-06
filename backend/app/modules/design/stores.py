"""Каталоги строительных магазинов → каталог отделки дизайн-проекта.

Магазин отдаёт товары одним из способов:

* фид YML (формат Яндекс Маркета): его публикуют почти все интернет-магазины и партнёрские сети;
  платформа забирает его по адресу раз в сутки или по кнопке;
* файл Excel или CSV по нашему шаблону (если фида нет или нужен разовый прайс).

Из фида берём только отделку, которую умеет считать дизайн-проект: ламинат, инженерную доску,
керамогранит, настенную плитку, краску, натяжные потолки, двери, плинтусы, светильники и
комплекты сантехники. Остальные товары пропускаем. Цену, наличие, фото и ссылку обновляем при
каждой загрузке; вид, стили и цвет, которые поправил закупщик, не трогаем.
"""

import csv
import html
import io
import re
import uuid
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx
from defusedxml import ElementTree as SafeET
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import utcnow
from app.domain.design import KIND_RULES
from app.models import DesignMaterial, StoreFeed

MAX_FEED_BYTES = 60 * 1024 * 1024
MAX_OFFERS = 5000
FETCH_TIMEOUT = 60


class FeedError(Exception):
    pass


# ---------- что это за товар ----------

# Порядок важен: сначала более узкие слова.
KIND_WORDS: list[tuple[str, tuple[str, ...]]] = [
    ("stretch", ("натяжн",)),
    ("plinth", ("плинтус",)),
    ("parquet", ("инженерн", "паркет", "массивная доска", "массив дуба")),
    ("laminate", ("ламинат",)),
    ("wall_tile", ("настенн", "облицовочн", "кафель", "плитка для стен", "под кирпич")),
    ("porcelain", ("керамогранит", "напольная плитка", "плитка напольная", "клинкер")),
    ("door", ("межкомнатн", "дверное полотно", "дверь")),
    ("light", ("светильник", "спот", "люстр", "трековый", "бра ")),
    ("paint", ("краска", "эмаль для стен")),
    ("sanitary", ("комплект сантехники", "комплект для санузла", "комплект: ", "набор сантехники")),
]
# Аксессуары и расходники, которые похожи на отделку по словам, но ею не являются.
NOT_FINISH = (
    "ручк",
    "петл",
    "замок",
    "доводчик",
    "уплотнител",
    "клей",
    "затирк",
    "грунт",
    "валик",
    "кисть",
    "подложк",
    "профиль",
    "аэрозол",
    "заглушк",
    "уголок",
    "соединител",
    "наличник",
    "добор",
    "колер",
    "входная",
)

DEFAULTS: dict[str, dict[str, Any]] = {
    "laminate": {"unit": "м²", "rate": 1.0, "pack": 2.0, "pack_word": "упак.", "pattern": "plank"},
    "parquet": {"unit": "м²", "rate": 1.0, "pack": 1.5, "pack_word": "упак.", "pattern": "plank"},
    "porcelain": {
        "unit": "м²",
        "rate": 1.0,
        "pack": 1.44,
        "pack_word": "кор.",
        "pattern": "tile60",
    },
    "wall_tile": {
        "unit": "м²",
        "rate": 1.0,
        "pack": 1.44,
        "pack_word": "кор.",
        "pattern": "tile30",
    },
    "paint": {"unit": "л", "rate": 0.25, "pack": 9.0, "pack_word": "ведро", "pattern": "paint"},
    "stretch": {"unit": "м²", "rate": 1.0, "pack": 1.0, "pack_word": "м²", "pattern": "none"},
    "door": {"unit": "шт", "rate": 1.0, "pack": 1.0, "pack_word": "комплект", "pattern": "door"},
    "plinth": {"unit": "м.п.", "rate": 1.0, "pack": 2.4, "pack_word": "планка", "pattern": "none"},
    "light": {"unit": "шт", "rate": 1.0, "pack": 1.0, "pack_word": "шт", "pattern": "none"},
    "sanitary": {
        "unit": "шт",
        "rate": 1.0,
        "pack": 1.0,
        "pack_word": "комплект",
        "pattern": "none",
    },
}
assert set(DEFAULTS) == set(KIND_RULES)

KIND_TITLES = {
    "laminate": "ламинат",
    "parquet": "инженерная доска",
    "porcelain": "керамогранит",
    "wall_tile": "плитка настенная",
    "paint": "краска",
    "stretch": "натяжной потолок",
    "door": "дверь",
    "plinth": "плинтус",
    "light": "светильник",
    "sanitary": "сантехника",
}
KIND_BY_TITLE = {v: k for k, v in KIND_TITLES.items()} | {k: k for k in KIND_TITLES}


def classify(text: str) -> str | None:
    t = f" {text.lower().replace('ё', 'е')} "
    for kind, words in KIND_WORDS:
        if any(w.replace("ё", "е") in t for w in words):
            # «Клей для плитки», «ручка для двери» — не отделка.
            if any(w in t for w in NOT_FINISH) and kind not in ("sanitary",):
                return None
            return kind
    return None


# ---------- цвет и стиль ----------

COLORS: list[tuple[tuple[str, ...], str]] = [
    (("светло-сер", "светлосер", "жемчуж"), "#D4D2CD"),
    (("темно-сер", "графит", "антрацит"), "#4A4A48"),
    (("черн",), "#262626"),
    (("молочн", "слоновая кость", "кремов", "ваниль"), "#F1ECE1"),
    (("светлый дуб", "дуб светл", "дуб нордик", "беленый", "скандинав"), "#D9C7A7"),
    (("бел",), "#F4F3EF"),
    (("бежев", "капучино", "латте"), "#E0CFB8"),
    (("песочн", "песок"), "#D8C6A4"),
    (("венге",), "#4A3528"),
    (("орех",), "#7B5A40"),
    (("дуб",), "#BE9A70"),
    (("бетон", "цемент"), "#BDBAB4"),
    (("мрамор",), "#E8E6E1"),
    (("сер",), "#B5B3AE"),
    (("олив", "хаки"), "#8C8F74"),
    (("шалфей", "мятн", "серо-зел"), "#9FB3A8"),
    (("зелен", "изумруд"), "#5E7D63"),
    (("голуб",), "#A9C2D4"),
    (("син",), "#3E5A78"),
    (("терракот", "кирпич"), "#B86B4B"),
    (("розов", "пудр"), "#E3C2BC"),
    (("коричн", "шоколад", "кофе"), "#7A5A44"),
    (("золот", "латун", "бронз"), "#C5A46D"),
    (("хром", "сталь", "никел"), "#CFD3D6"),
]
WOOD_KINDS = {"laminate", "parquet", "door", "plinth"}


def guess_color(text: str, kind: str) -> str:
    t = text.lower().replace("ё", "е")
    for words, hex_ in COLORS:
        if any(w in t for w in words):
            return hex_
    return "#C8A97E" if kind in WOOD_KINDS else "#D9D6D0"


def _lightness(hex_: str) -> float:
    r, g, b = (int(hex_[i : i + 2], 16) for i in (1, 3, 5))
    return (max(r, g, b) + min(r, g, b)) / 510


STYLE_WORDS: list[tuple[tuple[str, ...], tuple[str, ...]]] = [
    (("лофт", "кирпич", "бетон", "графит", "антрацит", "черн", "индустри"), ("loft", "minimal")),
    (
        ("елочк", "классик", "классич", "филенк", "патин", "золот", "латун", "мрамор"),
        ("neoclassic",),
    ),
    (("скандинав", "нордик", "беленый"), ("scandi",)),
    (("японд", "натурал", "олив", "песоч", "лен", "бамбук"), ("japandi",)),
    (("минимал", "серый", "бетон", "цемент"), ("minimal",)),
]


COLD_WORDS = ("бетон", "цемент", "графит", "антрацит", "кирпич", "индустри")


def guess_styles(text: str, color: str) -> list[str]:
    t = text.lower().replace("ё", "е")
    found: set[str] = set()
    for words, styles in STYLE_WORDS:
        if any(w in t for w in words):
            found.update(styles)
    light = _lightness(color)
    if light >= 0.78:
        found.update(("scandi", "minimal", "japandi"))
    elif light >= 0.5:
        found.update(("japandi", "neoclassic"))
    else:
        found.update(("loft", "minimal"))
    # Бетон, графит и кирпич — не тёплые японди и неоклассика, даже если оттенок средний:
    # иначе «Ламинат „Бетон серый“» попадал в японди. Светлый бетон годится и в скандинавский.
    if any(w in t for w in COLD_WORDS):
        found -= {"japandi", "neoclassic"} if light >= 0.78 else {"japandi", "neoclassic", "scandi"}
        found.add("minimal" if light >= 0.5 else "loft")
    order = ["scandi", "minimal", "loft", "neoclassic", "japandi"]
    return [s for s in order if s in found]


def guess_pattern(text: str, kind: str) -> str:
    t = text.lower().replace("ё", "е")
    if kind in ("laminate", "parquet") and ("елочк" in t or "шеврон" in t):
        return "herringbone"
    if kind in ("porcelain", "wall_tile"):
        if "кирпич" in t or "кабанчик" in t:
            return "brick"
        size = re.search(r"(\d{2,3})\s*[×xх*]\s*(\d{2,3})", t)
        if size:
            a, b = int(size.group(1)), int(size.group(2))
            if max(a, b) >= 100:
                return "tile120"
            return "tile60" if min(a, b) >= 45 else "tile30"
    return str(DEFAULTS[kind]["pattern"])


# ---------- числа ----------


def _num(value: object) -> float | None:
    if value is None:
        return None
    if isinstance(value, int | float):
        return float(value)
    text = re.sub(r"[\s ]", "", str(value)).replace(",", ".")
    m = re.search(r"\d+(?:\.\d+)?", text)
    if not m:
        return None
    try:
        return float(Decimal(m.group(0)))
    except InvalidOperation:
        return None


def _pack_from_params(kind: str, params: dict[str, str], title: str) -> float | None:
    """Сколько единиц (м², л, м) в одной упаковке — из характеристик товара или названия."""

    def find(*keys: str) -> float | None:
        for name, value in params.items():
            n = name.lower()
            if any(k in n for k in keys):
                v = _num(value)
                if v:
                    return v
        return None

    t = title.lower()
    if kind in ("laminate", "parquet", "porcelain", "wall_tile"):
        v = find(
            "в упаковке, м", "площадь упаковки", "площадь в упаковке", "м² в упаков", "м2 в упаков"
        )
        if v:
            return v
        m = re.search(r"(\d+[.,]?\d*)\s*м(?:²|2)\s*(?:в\s*)?(?:упак|кор)", t)
        return _num(m.group(1)) if m else None
    if kind == "paint":
        v = find("объем", "объём")
        if v:
            return v
        m = re.search(r"(\d+[.,]?\d*)\s*л\b", t)
        return _num(m.group(1)) if m else None
    if kind == "plinth":
        v = find("длина")
        if v:
            return v / 1000 if v > 20 else v  # мм → м
        m = re.search(r"(\d[.,]\d+|\d{4})\s*(м|мм)\b", t)
        if m:
            n = _num(m.group(1)) or 0
            return n / 1000 if m.group(2) == "мм" else n
    return None


def _price_per_pack(unit_text: str) -> bool:
    u = unit_text.lower()
    return any(w in u for w in ("упак", "уп.", "кор", "ведро", "банк", "планк", "шт"))


# ---------- разбор ----------


@dataclass
class Offer:
    external_id: str
    title: str
    price_rub: float
    category: str = ""
    brand: str | None = None
    url: str | None = None
    image_url: str | None = None
    available: bool = True
    params: dict[str, str] = field(default_factory=dict)
    # Из нашего шаблона Excel: всё задано явно.
    kind: str | None = None
    unit: str | None = None
    pack_size: float | None = None
    price_unit: str = ""
    color: str | None = None
    styles: list[str] | None = None
    # Карточка товара: артикул магазина, описание, все фото.
    vendor_code: str | None = None
    description: str | None = None
    images: list[str] = field(default_factory=list)


@dataclass
class Parsed:
    offers: list[Offer]
    problems: list[str]


def _https(url: str | None) -> str | None:
    if not url:
        return None
    url = url.strip()
    return url[:500] if url.startswith("https://") else None


MAX_SPECS = 25
MAX_IMAGES = 6
MAX_DESCRIPTION = 2000
# Служебные параметры фида, которые заказчику в характеристиках не нужны.
SERVICE_PARAMS = ("стиль", "единица", "ед. изм", "ед изм")


def clean_text(raw: str | None, limit: int = MAX_DESCRIPTION) -> str | None:
    """Описание из фида: без HTML-тегов и лишних пробелов."""
    if not raw:
        return None
    text = re.sub(r"<[^>]+>", " ", raw)
    text = re.sub(r"\s+", " ", html.unescape(text)).strip()
    if len(text) > limit:
        text = text[: limit - 1].rsplit(" ", 1)[0] + "…"
    return text or None


def specs_of(params: dict[str, str]) -> dict[str, str]:
    """Характеристики для карточки товара: параметры фида без служебных."""
    out: dict[str, str] = {}
    for k, v in params.items():
        if not k or not v or k.lower().startswith(SERVICE_PARAMS):
            continue
        out[k[:80]] = v[:200]
        if len(out) >= MAX_SPECS:
            break
    return out


def parse_specs(text: str) -> dict[str, str]:
    """«Ширина: 80 см; Цвет: белый» → {"Ширина": "80 см", "Цвет": "белый"}."""
    out: dict[str, str] = {}
    for part in re.split(r"[;\n]", text):
        if ":" in part:
            k, v = part.split(":", 1)
            if k.strip() and v.strip():
                out[k.strip()] = v.strip()
    return specs_of(out)


def parse_yml(data: bytes) -> Parsed:
    """Фид YML: <yml_catalog><shop><categories/><offers><offer/>…"""
    try:
        root = SafeET.fromstring(data)
    except SafeET.ParseError as exc:
        raise FeedError(f"Файл не похож на фид YML: {exc}") from None
    except Exception:  # noqa: BLE001 — defusedxml бросает свои исключения на опасный XML
        raise FeedError("Фид отклонён: в нём недопустимые конструкции XML") from None
    shop = root.find("shop") if root.tag != "shop" else root
    if shop is None:
        raise FeedError("В фиде нет раздела <shop>")
    cats: dict[str, tuple[str, str | None]] = {}
    for c in shop.iterfind("categories/category"):
        cats[c.get("id", "")] = ((c.text or "").strip(), c.get("parentId"))

    def path(cid: str | None) -> str:
        parts: list[str] = []
        seen: set[str] = set()
        while cid and cid in cats and cid not in seen:
            seen.add(cid)
            name, cid = cats[cid]
            parts.append(name)
        return " / ".join(reversed(parts))

    offers: list[Offer] = []
    problems: list[str] = []
    for o in shop.iterfind("offers/offer"):
        oid = (o.get("id") or "").strip()
        name = (o.findtext("name") or "").strip()
        if not name:
            # Формат vendor.model: имя из типа, бренда и модели.
            name = " ".join(
                x
                for x in (o.findtext("typePrefix"), o.findtext("vendor"), o.findtext("model"))
                if x
            ).strip()
        price = _num(o.findtext("price"))
        if not oid or not name:
            continue
        if price is None or price <= 0:
            problems.append(f"{name[:60]}: нет цены")
            continue
        currency = (o.findtext("currencyId") or "RUR").upper()
        if currency not in ("RUR", "RUB"):
            problems.append(f"{name[:60]}: цена не в рублях")
            continue
        params = {
            (p.get("name") or "").strip(): " ".join(
                x for x in ((p.text or "").strip(), (p.get("unit") or "").strip()) if x
            )
            for p in o.iterfind("param")
        }
        unit_text = next(
            (
                v
                for k, v in params.items()
                if k.lower().startswith(("единица", "ед. изм", "ед изм"))
            ),
            "",
        )
        # Стиль, если магазин его указал: «Стиль» = «скандинавский, японди».
        style_text = next(
            (v for k, v in params.items() if k.lower().startswith("стиль")), ""
        ).lower()
        styles = [v for w, v in STYLE_BY_WORD.items() if w in style_text]
        pictures = [u for u in (_https(x.text) for x in o.iterfind("picture")) if u]
        pictures = list(dict.fromkeys(pictures))[:MAX_IMAGES]
        offers.append(
            Offer(
                external_id=oid[:60],
                vendor_code=(o.findtext("vendorCode") or "").strip()[:100] or None,
                description=clean_text(o.findtext("description")),
                images=pictures,
                title=name[:300],
                styles=list(dict.fromkeys(styles)) or None,
                price_rub=price,
                category=path(o.findtext("categoryId")),
                brand=(o.findtext("vendor") or "").strip()[:100] or None,
                url=_https(o.findtext("url")),
                image_url=pictures[0] if pictures else None,
                available=(o.get("available") or "true").lower() != "false",
                params=params,
                price_unit=unit_text,
            )
        )
        if len(offers) >= MAX_OFFERS * 4:
            problems.append("В фиде слишком много товаров: взяли первые")
            break
    return Parsed(offers, problems)


# Шаблон Excel/CSV для магазина без фида.
TABLE_COLUMNS = [
    "Артикул",
    "Наименование",
    "Вид",
    "Бренд",
    "Цена, ₽",
    "Цена за",
    "В упаковке",
    "Цвет",
    "Стили",
    "Ссылка",
    "Фото",
    "В наличии",
    "Описание",
    "Характеристики",
]
TABLE_KEYS = {
    "id": ("артикул", "код", "sku", "id"),
    "title": ("наимен", "назван", "товар"),
    "kind": ("вид", "тип", "категор"),
    "brand": ("бренд", "производ", "марка"),
    "price": ("цена,", "цена ₽", "цена", "стоим"),
    "price_unit": ("цена за", "ед"),
    "pack": ("в упаков", "упаков", "фасов"),
    "color": ("цвет",),
    "styles": ("стил",),
    "url": ("ссылк", "url"),
    "image": ("фото", "картин", "изображ"),
    "available": ("налич", "остат"),
    "description": ("описан",),
    "specs": ("характер",),
}
STYLE_BY_WORD = {
    "скандинав": "scandi",
    "минимал": "minimal",
    "лофт": "loft",
    "неоклас": "neoclassic",
    "классик": "neoclassic",
    "классич": "neoclassic",
    "японди": "japandi",
}


def _header(row: list[str]) -> dict[str, int] | None:
    mapping: dict[str, int] = {}
    for col, raw in enumerate(row):
        text = raw.strip().lower()
        if not text:
            continue
        for key, words in TABLE_KEYS.items():
            if key in mapping:
                continue
            if key == "price" and text.startswith("цена за"):
                continue
            if key == "price_unit" and not text.startswith(("цена за", "ед")):
                continue
            if any(text.startswith(w) for w in words):
                mapping[key] = col
                break
    return mapping if {"title", "price"} <= set(mapping) else None


def parse_table(data: bytes, filename: str) -> Parsed:
    rows: list[list[str]]
    if filename.lower().endswith(".csv"):
        text = data.decode("utf-8-sig", errors="replace")
        dialect = csv.Sniffer().sniff(text[:4000], delimiters=";,\t") if text else csv.excel
        rows = [[c or "" for c in r] for r in csv.reader(io.StringIO(text), dialect)]
    else:
        try:
            wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        except Exception:  # noqa: BLE001
            raise FeedError("Не удалось открыть файл: нужен Excel (.xlsx), CSV или YML") from None
        ws = wb.worksheets[0]
        rows = [
            ["" if v is None else str(v) for v in r]
            for r in ws.iter_rows(values_only=True, max_row=MAX_OFFERS + 20)
        ]
    head = None
    start = 0
    for i, r in enumerate(rows[:15]):
        head = _header(r)
        if head:
            start = i + 1
            break
    if head is None:
        raise FeedError("Не нашли столбцы «Наименование» и «Цена». Скачайте шаблон и заполните его")

    def cell(r: list[str], key: str) -> str:
        i = head.get(key) if head else None
        return r[i].strip() if i is not None and i < len(r) else ""

    offers: list[Offer] = []
    problems: list[str] = []
    for n, r in enumerate(rows[start:], start=start + 1):
        title = cell(r, "title")
        if not title:
            continue
        price = _num(cell(r, "price"))
        if price is None or price <= 0:
            problems.append(f"Строка {n}: нет цены")
            continue
        kind_text = cell(r, "kind").lower().replace("ё", "е")
        kind = KIND_BY_TITLE.get(kind_text) or (classify(kind_text) if kind_text else None)
        styles_text = cell(r, "styles").lower()
        styles = [v for w, v in STYLE_BY_WORD.items() if w in styles_text] or None
        color = cell(r, "color")
        image = _https(cell(r, "image"))
        specs = parse_specs(cell(r, "specs"))
        if color and not color.startswith("#"):
            specs = {"Цвет": color, **specs}
        offers.append(
            Offer(
                external_id=(cell(r, "id") or f"row{n}")[:60],
                vendor_code=cell(r, "id")[:100] or None,
                description=clean_text(cell(r, "description")),
                images=[image] if image else [],
                title=title[:300],
                price_rub=price,
                brand=cell(r, "brand")[:100] or None,
                url=_https(cell(r, "url")),
                image_url=image,
                available=cell(r, "available").lower() not in ("нет", "0", "no", "false"),
                kind=kind,
                pack_size=_num(cell(r, "pack")),
                price_unit=cell(r, "price_unit"),
                color=color if re.fullmatch(r"#[0-9A-Fa-f]{6}", color) else None,
                styles=styles,
                params=specs,
            )
        )
    return Parsed(offers, problems)


def parse_any(data: bytes, filename: str) -> Parsed:
    head = data[:300].lstrip().lower()
    if (
        head.startswith(b"<?xml")
        or head.startswith(b"<yml_catalog")
        or filename.lower().endswith((".xml", ".yml"))
    ):
        return parse_yml(data)
    return parse_table(data, filename)


def table_template() -> bytes:
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Товары"
    ws.append(TABLE_COLUMNS)
    for c in ws[1]:
        c.font = Font(bold=True)
    ws.append(
        [
            "100200",
            "Ламинат 33 класс «Дуб натуральный» 8 мм",
            "ламинат",
            "Tarkett",
            2890,
            "упаковку",
            2.13,
            "дуб",
            "скандинавский, японди",
            "https://example-shop.ru/p/100200",
            "https://example-shop.ru/i/100200.jpg",
            "да",
            "Влагостойкий ламинат с фаской, замок Click",
            "Класс: 33; Толщина: 8 мм; Фаска: 4V",
        ]
    )
    ws.append(
        [
            "300400",
            "Краска интерьерная моющаяся белая",
            "краска",
            "Tikkurila",
            5490,
            "ведро",
            9,
            "белый",
            "",
            "",
            "",
            "да",
            "",
            "Объём: 9 л; Степень блеска: матовая",
        ]
    )
    for i, w in enumerate([12, 48, 18, 16, 10, 12, 12, 14, 26, 36, 36, 10, 40, 40], start=1):
        ws.column_dimensions[get_column_letter(i)].width = w
    notes = wb.create_sheet("Как заполнить")
    for line in (
        "Вид: " + ", ".join(KIND_TITLES.values()) + ". Пусто — определим по названию.",
        "Цена за: «м²», «л», «шт», «м» — цена за единицу; "
        "«упаковку», «ведро», «коробку» — за упаковку.",
        "В упаковке: сколько м², литров или метров в одной упаковке.",
        "Стили: скандинавский, минимализм, лофт, неоклассика, японди. Пусто — подберём по цвету.",
        "Ссылка и фото — только https.",
        "Описание и характеристики видит заказчик в карточке товара. "
        "Характеристики — через точку с запятой: «Ширина полотна: 600, 700, 800 мм; Цвет: белый».",
    ):
        notes.append([line])
    notes.column_dimensions["A"].width = 120
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


# ---------- запись в каталог ----------


@dataclass
class ImportStats:
    added: int = 0
    updated: int = 0
    hidden: int = 0
    skipped: int = 0
    problems: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "added": self.added,
            "updated": self.updated,
            "hidden": self.hidden,
            "skipped": self.skipped,
            "problems": self.problems[:30],
        }


def to_material_fields(offer: Offer) -> dict[str, Any] | None:
    text = f"{offer.category} {offer.title}"
    kind = offer.kind or classify(text)
    if kind is None:
        return None
    d = DEFAULTS[kind]
    pack = offer.pack_size or _pack_from_params(kind, offer.params, offer.title) or d["pack"]
    pack = max(0.01, min(float(pack), 1000.0))
    # Цена в фиде обычно за то, что кладут в корзину. Пересчитываем в цену за м², л или метр.
    per_pack = _price_per_pack(offer.price_unit) and kind not in ("door", "light", "sanitary")
    if not offer.price_unit and kind in ("paint",):
        per_pack = True  # краску всегда продают банками и вёдрами
    price_kop = round(offer.price_rub * 100 / (pack if per_pack else 1))
    color_text = " ".join([offer.params.get("Цвет", ""), offer.title])
    color = offer.color or guess_color(color_text, kind)
    unit_word = {"м²": "м²", "л": "л", "м.п.": "м"}.get(d["unit"], "")
    amount = f"{pack:g}".replace(".", ",")
    pack_title = (
        f"{d['pack_word']} {amount} {unit_word}" if unit_word and pack != 1 else d["pack_word"]
    )
    return {
        "kind": kind,
        "title": offer.title,
        "brand": offer.brand,
        "styles": offer.styles or guess_styles(text, color),
        "color": color,
        "pattern": guess_pattern(offer.title, kind),
        "unit": d["unit"],
        "price_kop": max(1, price_kop),
        "rate": d["rate"],
        "pack_size": pack,
        "pack_title": pack_title[:50],
        "url": offer.url,
        "image_url": offer.image_url,
        "in_stock": offer.available,
        "vendor_code": offer.vendor_code or offer.external_id,
        "description": offer.description,
        "specs": specs_of(offer.params),
        "images": offer.images or ([offer.image_url] if offer.image_url else []),
    }


# Поля, которые закупщик мог поправить руками: при обновлении фида их не трогаем.
KEEP_ON_UPDATE = {"kind", "styles", "color", "pattern", "rate"}


async def import_offers(db: AsyncSession, feed: StoreFeed, parsed: Parsed) -> ImportStats:
    stats = ImportStats(problems=list(parsed.problems))
    existing = {
        m.sku: m
        for m in (
            await db.execute(select(DesignMaterial).where(DesignMaterial.source == feed.code))
        ).scalars()
    }
    now = utcnow()
    seen: set[str] = set()
    for offer in parsed.offers:
        fields = to_material_fields(offer)
        if fields is None:
            stats.skipped += 1
            continue
        sku = f"{feed.code}:{offer.external_id}"
        if sku in seen:
            continue
        seen.add(sku)
        if len(seen) > MAX_OFFERS:
            stats.problems.append(f"Взяли первые {MAX_OFFERS} товаров отделки")
            break
        m = existing.get(sku)
        if m is None:
            db.add(
                DesignMaterial(
                    id=uuid.uuid4(),
                    sku=sku,
                    source=feed.code,
                    store_title=feed.title,
                    price_updated_at=now,
                    is_active=True,
                    **fields,
                )
            )
            stats.added += 1
        else:
            for k, v in fields.items():
                if k not in KEEP_ON_UPDATE:
                    setattr(m, k, v)
            m.store_title = feed.title
            m.price_updated_at = now
            m.is_active = True
            stats.updated += 1
    # Чего больше нет в каталоге магазина — прячем (выбор заказчика покажет «нет в продаже»).
    for sku, m in existing.items():
        if sku not in seen and m.is_active:
            m.is_active = False
            stats.hidden += 1
    feed.last_run_at = now
    feed.last_result = stats.as_dict()
    return stats


async def fetch_feed(url: str, transport: httpx.AsyncBaseTransport | None = None) -> bytes:
    if not url.startswith("https://"):
        raise FeedError("Адрес фида должен начинаться с https://")
    try:
        async with httpx.AsyncClient(
            timeout=FETCH_TIMEOUT, transport=transport, follow_redirects=True, max_redirects=3
        ) as client:
            async with client.stream(
                "GET", url, headers={"User-Agent": "SmartRemont-Feed/1.0"}
            ) as r:
                if r.status_code != 200:
                    raise FeedError(f"Магазин ответил кодом {r.status_code}")
                buf = bytearray()
                async for chunk in r.aiter_bytes():
                    buf.extend(chunk)
                    if len(buf) > MAX_FEED_BYTES:
                        raise FeedError("Фид больше 60 МБ: попросите магазин фид только по отделке")
                return bytes(buf)
    except httpx.HTTPError as exc:
        raise FeedError(f"Не удалось скачать фид: {type(exc).__name__}") from None


async def refresh_feed(
    db: AsyncSession, feed: StoreFeed, transport: httpx.AsyncBaseTransport | None = None
) -> ImportStats:
    if not feed.url:
        raise FeedError("У магазина не указан адрес фида — загрузите файл")
    try:
        data = await fetch_feed(feed.url, transport)
        return await import_offers(db, feed, parse_any(data, feed.url))
    except FeedError as exc:
        feed.last_run_at = utcnow()
        feed.last_result = {"error": str(exc)}
        raise
