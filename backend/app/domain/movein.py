"""«Заезжай и живи»: после ремонта (или ещё из дизайна) предлагаем заказчику готовую к жизни
квартиру — мебель, кухню, шкафы, технику, свет, декор и текстиль до постельного белья
и полотенец.

Комплект собирается по комнатам дизайн-проекта из шаблонов ниже. Цены шаблонов — ориентир
уровня «Базовый» в рублях; уровни «Комфорт» и «Премиум» умножают их на коэффициент из админки.
Каждую позицию можно купить у партнёра по ссылке (наш доход — партнёрская комиссия, денег за
мебель платформа не держит) или передать весь комплект менеджеру: тогда заказ идёт по пути
«Люкс» (``app/modules/lux``).
"""

from typing import TypedDict

# Категории партнёров и позиций. Порядок — порядок показа.
CATEGORIES: dict[str, str] = {
    "kitchen": "Кухни",
    "furniture": "Мебель",
    "wardrobe": "Шкафы и хранение",
    "appliances": "Бытовая техника",
    "lighting": "Свет",
    "textile": "Текстиль: бельё, полотенца, шторы",
    "tableware": "Посуда и кухонные мелочи",
    "bath": "Для ванной",
    "decor": "Декор и аксессуары",
}

TIERS: dict[str, str] = {"base": "Базовый", "comfort": "Комфорт", "premium": "Премиум"}
DEFAULT_TIER_FACTORS: dict[str, float] = {"base": 1.0, "comfort": 1.8, "premium": 3.2}

# Состояние позиции в комплекте.
ITEM_STATES = ("proposed", "approved", "bought")


class Tpl(TypedDict, total=False):
    cat: str
    title: str
    qty: int
    rub: int  # ориентир цены за штуку, уровень «Базовый»
    lux: str  # категория каталога «Люкс», если в «Премиуме» можно взять позицию оттуда
    visible: bool  # показывать ли на картинке «с мебелью» (мелочи не рисуем)


def _t(cat: str, title: str, rub: int, qty: int = 1, lux: str = "", visible: bool = True) -> Tpl:
    out: Tpl = {"cat": cat, "title": title, "qty": qty, "rub": rub, "visible": visible}
    if lux:
        out["lux"] = lux
    return out


TEMPLATES: dict[str, list[Tpl]] = {
    "living": [
        _t("furniture", "Диван трёхместный", 35_000, lux="sofa"),
        _t("furniture", "Кресло", 15_000, lux="armchair"),
        _t("furniture", "Журнальный столик", 6_000, lux="table"),
        _t("furniture", "ТВ-тумба", 9_000, lux="storage"),
        _t("appliances", "Телевизор 55 дюймов", 40_000),
        _t("decor", "Ковёр", 8_000, lux="rug"),
        _t("textile", "Шторы с карнизом", 7_000),
        _t("lighting", "Торшер", 4_000, lux="lighting"),
        _t("textile", "Декоративные подушки и плед", 3_500),
        _t("decor", "Картины, вазы и растения", 6_000),
    ],
    "bedroom": [
        _t("furniture", "Кровать 160×200", 25_000, lux="bed"),
        _t("furniture", "Матрас 160×200", 20_000),
        _t("furniture", "Прикроватная тумба", 4_000, qty=2, lux="storage"),
        _t("wardrobe", "Шкаф-купе", 35_000),
        _t("wardrobe", "Комод", 12_000, lux="storage"),
        _t("textile", "Комплект постельного белья", 3_500, qty=2, visible=False),
        _t("textile", "Одеяло и подушки", 6_000, visible=False),
        _t("textile", "Шторы блэкаут", 7_000),
        _t("lighting", "Прикроватный светильник", 2_000, qty=2, lux="lighting"),
        _t("decor", "Зеркало", 4_000),
    ],
    "kids": [
        _t("furniture", "Детская кровать с матрасом", 22_000),
        _t("furniture", "Стол и стул для занятий", 12_000),
        _t("wardrobe", "Шкаф для одежды", 20_000),
        _t("wardrobe", "Стеллаж для игрушек", 6_000),
        _t("textile", "Комплект постельного белья", 2_500, qty=2, visible=False),
        _t("decor", "Ковёр", 5_000),
        _t("textile", "Шторы", 5_000),
        _t("lighting", "Ночник", 1_500),
    ],
    "kitchen": [
        _t("kitchen", "Кухонный гарнитур", 120_000, lux="kitchen"),
        _t("appliances", "Холодильник", 45_000),
        _t("appliances", "Варочная панель", 20_000),
        _t("appliances", "Духовой шкаф", 25_000),
        _t("appliances", "Вытяжка", 12_000),
        _t("appliances", "Посудомоечная машина", 30_000),
        _t("appliances", "Микроволновая печь", 8_000, visible=False),
        _t("appliances", "Чайник и кофеварка", 9_000, visible=False),
        _t("furniture", "Обеденный стол", 15_000, lux="table"),
        _t("furniture", "Стул", 4_000, qty=4, lux="chair"),
        _t("tableware", "Кастрюли, сковороды и ножи", 12_000, visible=False),
        _t("tableware", "Сервиз, бокалы и столовые приборы", 8_000, visible=False),
        _t("textile", "Кухонные полотенца и скатерть", 1_500, visible=False),
        _t("lighting", "Светильник над столом", 5_000, lux="lighting"),
    ],
    "bathroom": [
        _t("bath", "Зеркало со шкафчиком", 9_000, lux="bath"),
        _t("appliances", "Стиральная машина", 35_000),
        _t("textile", "Банное полотенце", 1_500, qty=4, visible=False),
        _t("textile", "Халат", 3_000, qty=2, visible=False),
        _t("textile", "Коврик для ванной", 1_500),
        _t("bath", "Дозатор, стакан, мыльница, ёршик", 4_000),
        _t("bath", "Шторка или стекло для ванны", 4_000),
        _t("bath", "Корзина для белья", 2_500),
    ],
    "hallway": [
        _t("wardrobe", "Шкаф для верхней одежды", 30_000, lux="storage"),
        _t("furniture", "Обувница с сиденьем", 7_000),
        _t("decor", "Зеркало в полный рост", 6_000),
        _t("decor", "Вешалка, крючки и ключница", 3_000),
        _t("textile", "Коврик у двери", 1_500),
        _t("appliances", "Пылесос, утюг и гладильная доска", 20_000, visible=False),
    ],
    "balcony": [
        _t("furniture", "Столик и два кресла", 10_000),
        _t("bath", "Сушилка для белья", 3_000),
        _t("decor", "Растения в горшках", 4_000),
    ],
}

# Если в проекте нет комнат (дизайн делали не у нас), комплект собирается на типовую квартиру.
DEFAULT_ROOMS: list[dict[str, object]] = [
    {"key": "living", "name": "Гостиная", "type": "living", "area": 18},
    {"key": "bedroom", "name": "Спальня", "type": "bedroom", "area": 14},
    {"key": "kitchen", "name": "Кухня", "type": "kitchen", "area": 10},
    {"key": "bathroom", "name": "Санузел", "type": "bathroom", "area": 4},
    {"key": "hallway", "name": "Прихожая", "type": "hallway", "area": 6},
]


def tier_price_kop(rub: int, tier: str, factors: dict[str, float]) -> int:
    """Ориентир цены позиции в копейках на выбранном уровне, округлённый до 100 ₽."""
    f = factors.get(tier, DEFAULT_TIER_FACTORS.get(tier, 1.0))
    return int(round(rub * f / 100) * 100) * 100


def partner_link(template: str, query: str) -> str:
    """Ссылка на партнёра: в шаблон с ``{q}`` подставляется название позиции."""
    from urllib.parse import quote_plus

    return template.replace("{q}", quote_plus(query)) if "{q}" in template else template
