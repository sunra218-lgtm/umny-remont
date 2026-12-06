"""Переключатели «Купил сам» и «Найти дешевле». Администратор меняет их в админке
(вкладка «Каталог» → «Закупки по смете»), действуют сразу."""

from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import SiteSetting

SETTING_KEY = "purchases"


class SearchLink(BaseModel):
    title: str = Field(min_length=1, max_length=60)
    # Адрес поиска, {q} заменяется названием товара. Сюда же можно вписать партнёрскую ссылку.
    url: str = Field(min_length=10, max_length=500, pattern=r"^https://.+\{q\}")


DEFAULT_LINKS = [
    SearchLink(title="Яндекс Маркет", url="https://market.yandex.ru/search?text={q}"),
    SearchLink(title="Ozon", url="https://www.ozon.ru/search/?text={q}"),
    SearchLink(
        title="Wildberries", url="https://www.wildberries.ru/catalog/0/search.aspx?search={q}"
    ),
]


class PurchasesConfig(BaseModel):
    # «Купил сам»: заказчик и строитель вносят покупки с чеком или накладной.
    own_enabled: bool = True
    # «Найти дешевле»: цены того же товара в подключённых магазинах и ссылки на поиск.
    search_enabled: bool = True
    links: list[SearchLink] = Field(default_factory=lambda: list(DEFAULT_LINKS), max_length=10)


async def load(db: AsyncSession) -> PurchasesConfig:
    row = await db.get(SiteSetting, SETTING_KEY)
    if row and row.value:
        try:
            return PurchasesConfig.model_validate(row.value)
        except ValueError:
            pass
    return PurchasesConfig()


async def save(db: AsyncSession, cfg: PurchasesConfig) -> None:
    value = cfg.model_dump(mode="json")
    row = await db.get(SiteSetting, SETTING_KEY)
    if row is None:
        db.add(SiteSetting(key=SETTING_KEY, value=value))
    else:
        row.value = value
