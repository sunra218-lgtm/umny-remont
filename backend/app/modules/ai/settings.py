"""Какие нейросети работают на платформе. Выбор и версии моделей хранит база (админка →
«Нейросети»), поэтому переключение действует сразу и без разработчика. Ключи доступа —
только в .env на сервере: в базу и в браузер они не попадают.
"""

from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import SiteSetting

KEY = "ai"

Llm = Literal["auto", "yandexgpt", "gigachat", "off"]
Image = Literal["auto", "openai", "flux", "yandexart", "preview"]

LLM_ORDER: tuple[str, ...] = ("yandexgpt", "gigachat")
# Порядок «auto» для картинок: лучшее качество интерьеров → запасной в РФ → схема.
IMAGE_ORDER: tuple[str, ...] = ("openai", "yandexart")
FOREIGN: frozenset[str] = frozenset({"openai", "flux"})

MODEL = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9._:/-]+$")


class AiSettings(BaseModel):
    llm: Llm = "auto"
    image: Image = "auto"
    yandex_model: str = MODEL
    gigachat_model: str = MODEL
    openai_model: str = MODEL
    openai_quality: Literal["low", "medium", "high"] = "high"
    flux_model: str = MODEL


def defaults() -> AiSettings:
    s = get_settings()
    # Старая настройка DESIGN_RENDERER=yandexart по-прежнему включает YandexART.
    legacy = s.design_renderer == "yandexart" and s.ai_image == "auto"
    return AiSettings(
        llm=s.ai_llm,
        image="yandexart" if legacy else s.ai_image,
        yandex_model="yandexgpt/latest",
        gigachat_model="GigaChat-2-Pro",
        openai_model="gpt-image-2",
        flux_model="flux-pro-1.1",
    )


async def load(db: AsyncSession) -> AiSettings:
    base = defaults()
    row = await db.get(SiteSetting, KEY)
    if row is None or not isinstance(row.value, dict):
        return base
    try:
        return AiSettings(**{**base.model_dump(), **row.value})
    except ValueError:
        return base


async def save(db: AsyncSession, value: AiSettings) -> None:
    row = await db.get(SiteSetting, KEY)
    if row is None:
        db.add(SiteSetting(key=KEY, value=value.model_dump()))
    else:
        row.value = value.model_dump()


def has_key(provider: str) -> bool:
    s = get_settings()
    return {
        "yandexgpt": bool(s.yandex_api_key and s.yandex_folder_id),
        "yandexart": bool(s.yandex_api_key and s.yandex_folder_id),
        "gigachat": bool(s.gigachat_auth_key),
        "openai": bool(s.openai_api_key),
        "flux": bool(s.flux_api_key),
    }.get(provider, False)


def llm_chain(ai: AiSettings) -> list[str]:
    """Языковые модели по очереди: выбранная, затем остальные с ключом (если выбран auto)."""
    if ai.llm == "off":
        return []
    order = LLM_ORDER if ai.llm == "auto" else (ai.llm,)
    return [p for p in order if has_key(p)]


def image_chain(ai: AiSettings) -> list[str]:
    """Кто рисует картинки: выбранный, а если у него нет ключа или он сломался — YandexART.
    Пустой список — картинок нет, сайт показывает схему комнаты."""
    if ai.image == "preview":
        return []
    order = IMAGE_ORDER if ai.image == "auto" else (ai.image, "yandexart")
    return list(dict.fromkeys(p for p in order if has_key(p)))
