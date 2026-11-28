"""Маркетплейс: кто есть на платформе и какие заказы можно разместить.

Исполнители бывают разные: строительные компании, бригады, частные мастера, дизайнеры
интерьера, архитекторы, инженеры-проектировщики и смежные специалисты (умный дом, мебель на
заказ, окна, клининг и т. д.). Заказчик размещает заказ нужной категории — откликаются те,
кто такие заказы берёт.
"""

from app.domain.stage_types import STAGE_TYPES

# Вид исполнителя в профиле подрядчика (организации). Дизайнеры интерьера — отдельные профили
# людей («Ремонт с душой»), в общем каталоге они идут категорией designer.
KINDS: dict[str, str] = {
    "company": "Строительная компания",
    "brigade": "Бригада",
    "master": "Частный мастер",
    "architect": "Архитектор или архитектурное бюро",
    "engineer": "Инженер-проектировщик",
    "specialist": "Смежный специалист",
}
CATALOG_CATEGORIES = (*KINDS, "designer")

# Виды работ: этапы ремонта плюс работы смежных специалистов.
EXTRA_WORK_TYPES: dict[str, str] = {
    "smart_home": "Умный дом",
    "ventilation": "Вентиляция и кондиционеры",
    "heating": "Отопление и тёплые полы",
    "windows": "Окна и остекление",
    "furniture": "Мебель на заказ",
    "lighting": "Свет и электромонтаж приборов",
    "cleaning": "Клининг",
    "measuring": "Замер и обмер",
    "supervision": "Технадзор и приёмка",
}
WORK_TYPES: dict[str, str] = {**STAGE_TYPES, **EXTRA_WORK_TYPES}

# Категории заказов и кто на них откликается.
ORDER_CATEGORIES: dict[str, str] = {
    "repair": "Ремонт целиком",
    "works": "Отдельные работы",
    "design": "Дизайн-проект",
    "architecture": "Архитектурный проект",
    "engineering": "Инженерный проект",
}
BIDDER_KINDS: dict[str, frozenset[str]] = {
    "repair": frozenset({"company", "brigade", "master"}),
    "works": frozenset({"company", "brigade", "master", "specialist"}),
    "architecture": frozenset({"architect"}),
    "engineering": frozenset({"engineer", "company"}),
    # Дизайн-проект берут дизайнеры интерьера (профили людей), а не организации.
    "design": frozenset(),
}
# Подрядчик без заполненного профиля считается строительной компанией.
DEFAULT_KIND = "company"


def can_bid(category: str, kind: str | None) -> bool:
    return (kind or DEFAULT_KIND) in BIDDER_KINDS[category]
