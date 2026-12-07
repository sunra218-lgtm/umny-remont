"""Тарифы модели «Надзор + CRM» по странам.

Платформа международная: у каждой страны своя валюта, ставка НДС, длительность ремонта,
цены надзора и CRM. Включена пока только Россия; остальные страны заведены выключенными
(``active: False``) — администратор включает их в админке, когда будет готов запуск.

Цены — в основных единицах валюты (рубли, тенге, сумы, дирхамы), с НДС. Числа и обоснование —
/mnt/project-files/umny-remont-2.3/06_Nadzor_CRM_Tarify_i_unit-ekonomika_po_stranam.xlsx.

Конфиг хранится в ``site_settings`` под ключом ``nadzor``; пока админ его не менял, действует
``DEFAULT_CONFIG``. Названия тарифов и тексты — во фронтенде на нескольких языках (web/lib/i18n.ts),
здесь только коды.
"""

import copy
import math
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain import modules as M
from app.models import SiteSetting

Tariff = Literal["start", "standard", "lux", "control", "project", "builder"]
Billing = Literal["once", "monthly"]
CrmPlan = Literal["crew", "company", "pro"]
InspectorPack = Literal["one", "final", "pack3", "all"]
# Порядок показа. start/standard/lux — надзор с выездами эксперта (модель 06);
# control/project — сервис без взаиморасчётов (модель 09): система, дизайн, смета, отчёты и
# акты, а приёмщик — по желанию, отдельными выездами; builder — тот же «Контроль», но платит
# строитель за объект своего клиента.
TARIFFS: tuple[str, ...] = ("control", "project", "start", "standard", "lux", "builder")
REQUIRED_TARIFFS: tuple[str, ...] = ("start", "standard", "lux")
# Тарифы без выездов эксперта: стоп-точки не ждут инспектора, этап принимает заказчик сам
# (или заказанный им приёмщик).
SELF_ACCEPT_TARIFFS: tuple[str, ...] = ("control", "project", "builder")
# Тариф, который выбирает и оплачивает строитель, а не заказчик.
BUILDER_TARIFFS: tuple[str, ...] = ("builder",)
INSPECTOR_PACKS: tuple[str, ...] = ("one", "final", "pack3", "all")
CRM_PLANS: tuple[str, ...] = ("crew", "company", "pro")
SETTING_KEY = "nadzor"

# Версии оферт: меняются вместе с текстом на сайте (web/app/(site)/legal/...).
SUPERVISION_OFFER_VERSION = "2026-12-v2"
CRM_OFFER_VERSION = "2026-12-v1"

# Знаков после запятой у валюты (ISO 4217). Для всех валют запуска — 2.
CURRENCY_EXPONENT = {"RUB": 2, "KZT": 2, "UZS": 2, "AED": 2, "USD": 2, "EUR": 2}


class TariffIn(BaseModel):
    # Цена = base_price + (площадь − included_m2) × price_m2, но не меньше min_price.
    price_m2: Decimal = Field(ge=0, le=10_000_000)
    min_price: Decimal = Field(ge=0, le=1_000_000_000)
    visits: int = Field(ge=0, le=60)
    cameras: int = Field(ge=0, le=10)
    base_price: Decimal = Field(default=Decimal(0), ge=0, le=1_000_000_000)
    included_m2: Decimal = Field(default=Decimal(0), ge=0, le=2000)
    # Помесячно: фиксированный платёж в месяц вместо надбавки к разовой цене.
    monthly_price: Decimal | None = Field(default=None, gt=0, le=1_000_000_000)
    enabled: bool = True

    @model_validator(mode="after")
    def _has_price(self) -> "TariffIn":
        if self.price_m2 <= 0 and self.base_price <= 0:
            raise ValueError("У тарифа нужна цена: за м² или за объект")
        return self


class InspectorIn(BaseModel):
    """Наш приёмщик по желанию заказчика: цены выездов и пакетов (с НДС)."""

    one: Decimal = Field(gt=0, le=1_000_000_000)  # приёмка этапа
    final: Decimal = Field(gt=0, le=1_000_000_000)  # финальная приёмка
    pack3: Decimal = Field(gt=0, le=1_000_000_000)  # 3 приёмки
    all: Decimal = Field(gt=0, le=1_000_000_000)  # каждый этап
    all_visits: int = Field(ge=2, le=30)


PACK_VISITS_FIXED = {"one": 1, "final": 1, "pack3": 3}


def pack_visits(inspector: InspectorIn, pack: str) -> int:
    return inspector.all_visits if pack == "all" else PACK_VISITS_FIXED[pack]


class CrmIn(BaseModel):
    crew: Decimal = Field(gt=0, le=100_000_000)
    company: Decimal = Field(gt=0, le=100_000_000)
    pro: Decimal = Field(gt=0, le=100_000_000)


class CountryIn(BaseModel):
    active: bool = False
    currency: str = Field(min_length=3, max_length=3, pattern="^[A-Z]{3}$")
    # Язык и формат чисел по умолчанию для страны (BCP 47).
    locale: str = Field(min_length=2, max_length=10)
    vat_pct: Decimal = Field(ge=0, le=50)
    crm_vat_pct: Decimal = Field(ge=0, le=50)
    duration_months: int = Field(ge=1, le=24)
    monthly_markup_pct: Decimal = Field(ge=0, le=50)
    tariffs: dict[Tariff, TariffIn]
    crm: CrmIn
    crm_trial_days: int = Field(ge=0, le=90)
    inspector: InspectorIn | None = None
    # Скидка в % от цены тарифа за каждый выключенный на объекте модуль (app/domain/modules.py).
    module_discounts: dict[str, Decimal] = Field(
        default_factory=lambda: {k: Decimal(v) for k, v in M.DEFAULT_DISCOUNTS.items()}
    )

    @model_validator(mode="after")
    def _all_tariffs(self) -> "CountryIn":
        if not set(REQUIRED_TARIFFS) <= set(self.tariffs):
            raise ValueError("Нужны тарифы start, standard, lux")
        if self.currency not in CURRENCY_EXPONENT:
            raise ValueError(f"Валюта {self.currency} пока не поддерживается")
        for k, v in self.module_discounts.items():
            if k not in M.MODULES:
                raise ValueError(f"Неизвестный модуль {k!r}")
            if not 0 <= v <= M.MAX_DISCOUNT_PCT:
                raise ValueError(f"Скидка за модуль — от 0 до {M.MAX_DISCOUNT_PCT} %")
        for k, v in M.DEFAULT_DISCOUNTS.items():
            self.module_discounts.setdefault(k, Decimal(v))
        return self


class NadzorConfig(BaseModel):
    countries: dict[str, CountryIn]

    @model_validator(mode="before")
    @classmethod
    def _fill_new(cls, data: Any) -> Any:
        """Конфиг, сохранённый в админке до появления новых тарифов, дополняем значениями по
        умолчанию, а не отбрасываем целиком."""
        if not isinstance(data, dict) or not isinstance(data.get("countries"), dict):
            return data
        data = copy.deepcopy(data)
        for code, c in data["countries"].items():
            base = DEFAULT_CONFIG["countries"].get(code)
            if not isinstance(c, dict) or base is None:
                continue
            tariffs = c.setdefault("tariffs", {})
            if isinstance(tariffs, dict):
                for k, v in base["tariffs"].items():
                    tariffs.setdefault(k, copy.deepcopy(v))
            if c.get("inspector") is None and base.get("inspector"):
                c["inspector"] = copy.deepcopy(base["inspector"])
        return data

    @model_validator(mode="after")
    def _codes(self) -> "NadzorConfig":
        for code in self.countries:
            if len(code) != 2 or not code.isupper():
                raise ValueError(f"Код страны {code!r}: две заглавные латинские буквы (ISO 3166)")
        if not any(c.active for c in self.countries.values()):
            raise ValueError("Должна быть включена хотя бы одна страна")
        return self


def _t(price: int | float, min_price: int, visits: int, cameras: int) -> dict[str, Any]:
    return {"price_m2": price, "min_price": min_price, "visits": visits, "cameras": cameras}


def _svc(
    base: int | float, monthly: int | float | None, price_m2: int | float = 0, included_m2: int = 0
) -> dict[str, Any]:
    """Тариф сервиса без выездов: цена за объект, помесячно — фиксированный платёж."""
    return {
        "price_m2": price_m2,
        "min_price": 0,
        "visits": 0,
        "cameras": 0,
        "base_price": base,
        "included_m2": included_m2,
        "monthly_price": monthly,
    }


def _insp(
    one: int | float, final: int | float, pack3: int | float, all_: int | float
) -> dict[str, Any]:
    return {"one": one, "final": final, "pack3": pack3, "all": all_, "all_visits": 6}


DEFAULT_CONFIG: dict[str, Any] = {
    "countries": {
        "RU": {
            "active": True,
            "currency": "RUB",
            "locale": "ru-RU",
            "vat_pct": 22,
            "crm_vat_pct": 0,
            "duration_months": 4,
            "monthly_markup_pct": 5,
            "tariffs": {
                "control": _svc(14900, 4900),
                "project": _svc(39900, None, 490, 60),
                "builder": _svc(6900, None),
                "start": _t(900, 40_000, 4, 0),
                "standard": _t(1700, 80_000, 8, 1),
                "lux": _t(2600, 130_000, 12, 2),
            },
            "crm": {"crew": 2900, "company": 7900, "pro": 14900},
            "crm_trial_days": 14,
            "inspector": _insp(7900, 9900, 22900, 39900),
        },
        "KZ": {
            "active": False,
            "currency": "KZT",
            "locale": "ru-KZ",
            "vat_pct": 16,
            "crm_vat_pct": 0,
            "duration_months": 3,
            "monthly_markup_pct": 5,
            "tariffs": {
                "control": _svc(39900, 12900),
                "project": _svc(99000, None, 1200, 60),
                "builder": _svc(19900, None),
                "start": _t(2400, 120_000, 4, 0),
                "standard": _t(4200, 220_000, 7, 1),
                "lux": _t(7000, 380_000, 10, 2),
            },
            "crm": {"crew": 15000, "company": 40000, "pro": 75000},
            "crm_trial_days": 14,
            "inspector": _insp(24900, 29900, 69900, 119000),
        },
        "UZ": {
            "active": False,
            "currency": "UZS",
            "locale": "uz-UZ",
            "vat_pct": 12,
            "crm_vat_pct": 0,
            "duration_months": 3,
            "monthly_markup_pct": 5,
            "tariffs": {
                "control": _svc(449000, 149000),
                "project": _svc(1190000, None, 14000, 60),
                "builder": _svc(199000, None),
                "start": _t(38000, 2_000_000, 4, 0),
                "standard": _t(72000, 3_800_000, 7, 1),
                "lux": _t(110000, 6_000_000, 10, 2),
            },
            "crm": {"crew": 250000, "company": 650000, "pro": 1200000},
            "crm_trial_days": 14,
            "inspector": _insp(290000, 390000, 890000, 1490000),
        },
        "AE": {
            "active": False,
            "currency": "AED",
            "locale": "en-AE",
            "vat_pct": 5,
            "crm_vat_pct": 5,
            "duration_months": 3,
            "monthly_markup_pct": 5,
            "tariffs": {
                "control": _svc(449, 149),
                "project": _svc(1990, None, 18, 90),
                "builder": _svc(199, None),
                "start": _t(45, 3500, 4, 0),
                "standard": _t(80, 6500, 7, 1),
                "lux": _t(140, 12000, 10, 2),
            },
            "crm": {"crew": 199, "company": 499, "pro": 999},
            "crm_trial_days": 14,
            "inspector": _insp(650, 1490, 2290, 3490),
        },
    }
}

DEFAULT_COUNTRY = "RU"


async def load_config(db: AsyncSession) -> NadzorConfig:
    row = await db.get(SiteSetting, SETTING_KEY)
    raw = row.value if row else None
    if raw:
        try:
            return NadzorConfig.model_validate(raw)
        except ValueError:
            pass  # испорченный конфиг не должен ронять оплату: берём значения по умолчанию
    return NadzorConfig.model_validate(copy.deepcopy(DEFAULT_CONFIG))


def to_minor(amount: Decimal | int | float, currency: str) -> int:
    exp = CURRENCY_EXPONENT.get(currency, 2)
    return int((Decimal(str(amount)) * (10**exp)).to_integral_value())


@dataclass
class Quote:
    country: str
    currency: str
    tariff: str
    billing: str
    area_m2: Decimal
    price_m2_minor: int
    months: int
    # Цена разовой оплаты (с НДС).
    once_minor: int
    # Итог по выбранному способу оплаты и сумма одного платежа.
    total_minor: int
    installment_minor: int
    visits: int
    cameras: int
    vat_pct: Decimal
    # Скидка за выключенные модули объекта, % (0 — все модули тарифа включены).
    discount_pct: Decimal = Decimal(0)
    # Цена до скидки за модули (разовая).
    full_once_minor: int = 0


def _discounted(minor: int, pct: Decimal) -> int:
    return int((Decimal(minor) * (100 - pct) / 100).to_integral_value())


def quote(
    cfg: NadzorConfig,
    country: str,
    tariff: str,
    billing: str,
    area_m2: Decimal,
    off: list[str] | tuple[str, ...] = (),
) -> Quote:
    """Цена тарифа. ``off`` — модули, выключенные на объекте: за каждый, что входит в тариф,
    цена снижается на ``module_discounts`` %; без приёмщика выезды эксперта в тариф не входят."""
    c = cfg.countries[country]
    t = c.tariffs[tariff]  # type: ignore[index]
    pct = M.discount_pct(tariff, off, c.module_discounts)
    price_m2 = to_minor(t.price_m2, c.currency)
    billable_m2 = max(Decimal(0), area_m2 - t.included_m2)
    full_once = max(
        to_minor(t.base_price + t.price_m2 * billable_m2, c.currency),
        to_minor(t.min_price, c.currency),
    )
    once = _discounted(full_once, pct)
    if billing == "monthly":
        months = c.duration_months
        if t.monthly_price is not None:
            installment = _discounted(to_minor(t.monthly_price, c.currency), pct)
        else:
            with_markup = Decimal(once) * (1 + c.monthly_markup_pct / 100)
            installment = math.ceil(with_markup / months)
        total = installment * months
    else:
        months, installment, total = 1, once, once
    return Quote(
        country=country,
        currency=c.currency,
        tariff=tariff,
        billing=billing,
        area_m2=area_m2,
        price_m2_minor=price_m2,
        months=months,
        once_minor=once,
        total_minor=total,
        installment_minor=installment,
        visits=0 if "inspector" in off else t.visits,
        cameras=t.cameras,
        vat_pct=c.vat_pct,
        discount_pct=pct,
        full_once_minor=full_once,
    )
