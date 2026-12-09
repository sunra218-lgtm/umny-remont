"""Модули объекта: что на объекте делает сервис, а что — специалист, который привёл клиента.

Основа объекта есть всегда: смета, этапы, фотоотчёты, договор и акты. Сверху — модули, которые
включаются и выключаются на каждом объекте:

* ``design`` — дизайн-проект в сервисе (Мира, визуализации, подбор отделки). Выключен — проект
  делает свой дизайнер или архитектор и прикладывает ссылку на него к объекту.
* ``materials`` — подбор и закупка материалов через сервис (заявки, корзины, доставка).
* ``nadzor`` — контроль сервиса: сигналы «этап принят — можно платить / не платите».
* ``inspector`` — выезды наших специалистов: замер, проверки, приёмка этапов.
* ``movein`` — «Заезжай и живи»: мебель, кухня, техника, текстиль и декор под ключ по
  комнатам, у партнёров или через менеджера (``app/domain/movein.py``). В цену тарифа не входит.

Готовые наборы по ролям (``PRESETS``) — кто привёл клиента. Заказчик всегда видит объект
целиком; набор решает только, какую часть работы делает сервис.

Цена тарифа сервиса считается по включённым модулям: за каждый выключенный модуль, который
входит в тариф, — скидка в процентах (настраивается в админке по странам, ``module_discounts``).
"""

from collections.abc import Iterable
from decimal import Decimal

MODULES: tuple[str, ...] = ("design", "materials", "nadzor", "inspector", "movein")

# Готовые наборы. Порядок — порядок показа.
PRESETS: dict[str, tuple[str, ...]] = {
    # Заказчик пришёл сам — доступно всё.
    "customer": MODULES,
    # Клиента привёл дизайнер или архитектор: проект его, остальное делает сервис.
    "designer": ("materials", "nadzor", "inspector"),
    # Строитель со своим клиентом: только основа — смета, этапы, отчёты, договор и акты.
    "builder": (),
    # Риелтор передаёт клиента целиком.
    "realtor": MODULES,
}
# Набор, который не совпадает ни с одним готовым.
CUSTOM = "custom"

# В «Под ключ» с безопасной оплатой без приёмки и контроля банк не выпускает деньги за этап.
REQUIRED_TURNKEY: tuple[str, ...] = ("nadzor", "inspector")

# Какие модули входят в цену тарифа сервиса. Приёмщик в «Контроле» и «Проект + Контроль»
# покупается отдельно, поэтому в цену тарифа не входит.
TARIFF_MODULES: dict[str, tuple[str, ...]] = {
    "control": ("materials", "nadzor"),
    "project": ("design", "materials", "nadzor"),
    "builder": (),
    "start": ("materials", "nadzor", "inspector"),
    "standard": ("materials", "nadzor", "inspector"),
    "lux": ("materials", "nadzor", "inspector"),
}

# Скидка в % от цены тарифа за выключенный модуль (по умолчанию; в админке — по странам).
DEFAULT_DISCOUNTS: dict[str, int] = {"design": 60, "materials": 10, "nadzor": 20, "inspector": 40}
# Больше этой доли цена не снижается, сколько бы модулей ни выключили.
MAX_DISCOUNT_PCT = 80

# Тип партнёра, который привёл клиента → набор для его новых объектов.
PARTNER_PRESET = {"designer": "designer", "builder": "builder", "realtor": "realtor"}


def normalize(modules: Iterable[str] | None, work_model: str = "turnkey") -> list[str]:
    """Модули в каноническом порядке; неизвестные отбрасываются. ``None`` — все модули."""
    chosen = set(MODULES if modules is None else modules)
    if work_model != "nadzor":
        chosen |= set(REQUIRED_TURNKEY)
    return [m for m in MODULES if m in chosen]


def preset_of(modules: Iterable[str], work_model: str = "turnkey") -> str:
    """Название готового набора для этих модулей или ``custom``."""
    current = normalize(modules, work_model)
    for name, mods in PRESETS.items():
        if normalize(mods, work_model) == current:
            return name
    return CUSTOM


def is_on(modules: Iterable[str] | None, module: str) -> bool:
    return modules is None or module in modules


def discount_pct(tariff: str, off: Iterable[str], discounts: dict[str, Decimal]) -> Decimal:
    """Скидка тарифа за выключенные модули, в процентах."""
    included = TARIFF_MODULES.get(tariff, ())
    total = sum(
        (Decimal(discounts.get(m, DEFAULT_DISCOUNTS.get(m, 0))) for m in set(off) if m in included),
        Decimal(0),
    )
    return min(total, Decimal(MAX_DISCOUNT_PCT))


def off_modules(modules: Iterable[str] | None) -> list[str]:
    if modules is None:
        return []
    on = set(modules)
    return [m for m in MODULES if m not in on]


TITLES_RU = {
    "design": "Дизайн-проект",
    "materials": "Материалы",
    "nadzor": "Контроль оплаты этапов",
    "inspector": "Выезды специалиста",
    "movein": "Заезжай и живи",
}


def require(obj: object, module: str) -> None:
    """Отказ, если модуль на объекте выключен: эту часть работы ведёт не сервис."""
    from app.core.problems import Problem

    if not is_on(getattr(obj, "modules", None), module):
        raise Problem(
            409,
            "module-off",
            f"Модуль «{TITLES_RU[module]}» на этом объекте выключен",
            "Эту часть работы ведёт ваш специалист. Включить модуль можно на странице объекта "
            "в блоке «Что делает сервис».",
            module=module,
        )
