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

from app.models import SiteSetting

Tariff = Literal["start", "standard", "lux"]
Billing = Literal["once", "monthly"]
CrmPlan = Literal["crew", "company", "pro"]
TARIFFS: tuple[str, ...] = ("start", "standard", "lux")
CRM_PLANS: tuple[str, ...] = ("crew", "company", "pro")
SETTING_KEY = "nadzor"

# Версии оферт: меняются вместе с текстом на сайте (web/app/(site)/legal/...).
SUPERVISION_OFFER_VERSION = "2026-12-v1"
CRM_OFFER_VERSION = "2026-12-v1"

# Знаков после запятой у валюты (ISO 4217). Для всех валют запуска — 2.
CURRENCY_EXPONENT = {"RUB": 2, "KZT": 2, "UZS": 2, "AED": 2, "USD": 2, "EUR": 2}


class TariffIn(BaseModel):
    price_m2: Decimal = Field(gt=0, le=10_000_000)
    min_price: Decimal = Field(ge=0, le=1_000_000_000)
    visits: int = Field(ge=1, le=60)
    cameras: int = Field(ge=0, le=10)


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

    @model_validator(mode="after")
    def _all_tariffs(self) -> "CountryIn":
        if set(self.tariffs) != set(TARIFFS):
            raise ValueError("Нужны все три тарифа: start, standard, lux")
        if self.currency not in CURRENCY_EXPONENT:
            raise ValueError(f"Валюта {self.currency} пока не поддерживается")
        return self


class NadzorConfig(BaseModel):
    countries: dict[str, CountryIn]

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
                "start": _t(900, 40_000, 4, 0),
                "standard": _t(1700, 80_000, 8, 1),
                "lux": _t(2600, 130_000, 12, 2),
            },
            "crm": {"crew": 2900, "company": 7900, "pro": 14900},
            "crm_trial_days": 14,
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
                "start": _t(2400, 120_000, 4, 0),
                "standard": _t(4200, 220_000, 7, 1),
                "lux": _t(7000, 380_000, 10, 2),
            },
            "crm": {"crew": 15000, "company": 40000, "pro": 75000},
            "crm_trial_days": 14,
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
                "start": _t(38000, 2_000_000, 4, 0),
                "standard": _t(72000, 3_800_000, 7, 1),
                "lux": _t(110000, 6_000_000, 10, 2),
            },
            "crm": {"crew": 250000, "company": 650000, "pro": 1200000},
            "crm_trial_days": 14,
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
                "start": _t(45, 3500, 4, 0),
                "standard": _t(80, 6500, 7, 1),
                "lux": _t(140, 12000, 10, 2),
            },
            "crm": {"crew": 199, "company": 499, "pro": 999},
            "crm_trial_days": 14,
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


def quote(cfg: NadzorConfig, country: str, tariff: str, billing: str, area_m2: Decimal) -> Quote:
    c = cfg.countries[country]
    t = c.tariffs[tariff]  # type: ignore[index]
    price_m2 = to_minor(t.price_m2, c.currency)
    once = max(to_minor(t.price_m2 * area_m2, c.currency), to_minor(t.min_price, c.currency))
    if billing == "monthly":
        months = c.duration_months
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
        visits=t.visits,
        cameras=t.cameras,
        vat_pct=c.vat_pct,
    )
