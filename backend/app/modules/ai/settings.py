"""Какие нейросети работают на платформе. Выбор и версии моделей хранит база (админка →
«Нейросети»), поэтому переключение действует сразу и без разработчика. Ключи доступа —
только в .env на сервере: в базу и в браузер они не попадают.
"""

import base64
import hashlib
from typing import Literal

from cryptography.fernet import Fernet, InvalidToken
from pydantic import BaseModel, Field, PrivateAttr
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import SiteSetting

KEY = "ai"
TUNNEL_KEY = "ai_tunnel"

Llm = Literal["auto", "yandexgpt", "gigachat", "tunnel", "off"]
Image = Literal["auto", "openai", "flux", "yandexart", "preview"]

# В «auto» сначала российские модели, туннель — если их ключей нет.
LLM_ORDER: tuple[str, ...] = ("yandexgpt", "gigachat", "tunnel")
# Порядок «auto» для картинок: лучшее качество интерьеров → запасной в РФ → схема.
IMAGE_ORDER: tuple[str, ...] = ("openai", "yandexart")
FOREIGN: frozenset[str] = frozenset({"openai", "flux", "tunnel"})

MODEL = Field(min_length=1, max_length=80, pattern=r"^[A-Za-z0-9._:/-]+$")


class AiSettings(BaseModel):
    llm: Llm = "auto"
    image: Image = "auto"
    yandex_model: str = MODEL
    gigachat_model: str = MODEL
    openai_model: str = MODEL
    openai_quality: Literal["low", "medium", "high"] = "high"
    # Текстовая модель туннеля для чата Миры (SmartAPI и другие OpenAI-совместимые).
    tunnel_chat_model: str = Field(
        default="gpt-4o-mini", min_length=1, max_length=80, pattern=r"^[A-Za-z0-9._:/-]+$"
    )
    flux_model: str = MODEL
    # Потолок расхода на нейросети. Выключатель в админке «Нейросети»; по умолчанию включён.
    limits_on: bool = True
    # Картинок комнат на один объект за 30 дней (перерисовки после правок тоже считаются).
    images_per_object_month: int = Field(default=30, ge=1, le=1000)
    # Картинок на всю платформу за 30 дней — общий потолок счёта у туннеля.
    images_platform_month: int = Field(default=3000, ge=1, le=1_000_000)
    # Вопросов Мире от одного человека по одному объекту за сутки.
    mira_per_user_day: int = Field(default=60, ge=1, le=10_000)
    _tunnel: "Tunnel" = PrivateAttr(default_factory=lambda: Tunnel())


class Tunnel(BaseModel):
    """Туннель к OpenAI, заданный в админке. Перекрывает OPENAI_BASE_URL и OPENAI_API_KEY."""

    base_url: str | None = None
    key: str | None = None  # расшифрованный; наружу из API не отдаётся


def _fernet() -> Fernet:
    # Ключ шифрования выводится из JWT_SECRET: в базе ключ туннеля лежит только зашифрованным.
    raw = hashlib.sha256(("ai-tunnel:" + get_settings().jwt_secret).encode()).digest()
    return Fernet(base64.urlsafe_b64encode(raw))


async def load_tunnel(db: AsyncSession) -> Tunnel:
    row = await db.get(SiteSetting, TUNNEL_KEY)
    if row is None or not isinstance(row.value, dict):
        return Tunnel()
    key = None
    if row.value.get("key_enc"):
        try:
            key = _fernet().decrypt(str(row.value["key_enc"]).encode()).decode()
        except InvalidToken:
            key = None  # сменили JWT_SECRET — ключ нужно ввести заново
    return Tunnel(base_url=row.value.get("base_url") or None, key=key)


async def save_tunnel(
    db: AsyncSession, base_url: str | None, key: str | None, clear_key: bool
) -> None:
    row = await db.get(SiteSetting, TUNNEL_KEY)
    value = dict(row.value) if row is not None and isinstance(row.value, dict) else {}
    value["base_url"] = base_url
    if clear_key:
        value.pop("key_enc", None)
    elif key:
        value["key_enc"] = _fernet().encrypt(key.encode()).decode()
    if row is None:
        db.add(SiteSetting(key=TUNNEL_KEY, value=value))
    else:
        row.value = value


def openai_base(ai: AiSettings) -> str:
    return (ai._tunnel.base_url or get_settings().openai_base_url).rstrip("/")


def openai_key(ai: AiSettings) -> str | None:
    return ai._tunnel.key or get_settings().openai_api_key


def key_hint(ai: AiSettings) -> str | None:
    """Последние 4 знака ключа OpenAI — чтобы было видно, какой стоит."""
    key = openai_key(ai)
    return f"…{key[-4:]}" if key and len(key) > 8 else ("задан" if key else None)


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
    value = defaults()
    row = await db.get(SiteSetting, KEY)
    if row is not None and isinstance(row.value, dict):
        try:
            value = AiSettings(**{**value.model_dump(), **row.value})
        except ValueError:
            pass
    value._tunnel = await load_tunnel(db)
    return value


async def save(db: AsyncSession, value: AiSettings) -> None:
    row = await db.get(SiteSetting, KEY)
    if row is None:
        db.add(SiteSetting(key=KEY, value=value.model_dump()))
    else:
        row.value = value.model_dump()


def has_key(provider: str, ai: AiSettings | None = None) -> bool:
    s = get_settings()
    return {
        "yandexgpt": bool(s.yandex_api_key and s.yandex_folder_id),
        "yandexart": bool(s.yandex_api_key and s.yandex_folder_id),
        "gigachat": bool(s.gigachat_auth_key),
        "openai": bool(openai_key(ai) if ai else s.openai_api_key),
        "tunnel": bool(openai_key(ai) if ai else s.openai_api_key),
        "flux": bool(s.flux_api_key),
    }.get(provider, False)


def llm_chain(ai: AiSettings) -> list[str]:
    """Языковые модели по очереди: выбранная, затем остальные с ключом (если выбран auto)."""
    if ai.llm == "off":
        return []
    order = LLM_ORDER if ai.llm == "auto" else (ai.llm,)
    return [p for p in order if has_key(p, ai)]


def image_chain(ai: AiSettings) -> list[str]:
    """Кто рисует картинки: выбранный, а если у него нет ключа или он сломался — YandexART.
    Пустой список — картинок нет, сайт показывает схему комнаты."""
    if ai.image == "preview":
        return []
    order = IMAGE_ORDER if ai.image == "auto" else (ai.image, "yandexart")
    return list(dict.fromkeys(p for p in order if has_key(p, ai)))
