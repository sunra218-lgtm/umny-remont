"""Админка → «Нейросети»: кто отвечает в чате и кто рисует картинки, какие версии моделей.

Ключи здесь не показываются и не меняются — только видно, задан ли ключ на сервере.
"""

import httpx
from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from app.core.audit import audit
from app.core.config import get_settings
from app.core.deps import DbSession, PlatformAdmin, client_ip
from app.modules.ai import limits
from app.modules.ai import settings as ai

router = APIRouter(tags=["ai"])


class Provider(BaseModel):
    key: str
    title: str
    kind: str  # llm | image
    abroad: bool
    has_key: bool
    note: str


class AiOut(BaseModel):
    settings: ai.AiSettings
    providers: list[Provider]
    llm_active: str | None
    image_active: str | None
    openai_base_url: str
    openai_key_hint: str | None  # «…a1b2» — сам ключ не показываем
    tunnel_from_admin: bool
    flux_base_url: str
    # Сколько картинок нарисовано за 30 дней — рядом с потолком в админке.
    images_month: int = 0


def _providers(value: ai.AiSettings) -> list[Provider]:
    rows = [
        ("yandexgpt", "YandexGPT", "llm", False, "Яндекс Облако, данные в РФ"),
        ("gigachat", "GigaChat", "llm", False, "Сбер, данные в РФ"),
        (
            "tunnel",
            "Модель туннеля",
            "llm",
            True,
            "Через туннель OpenAI. Уходит только обезличенный проект",
        ),
        ("openai", "OpenAI gpt-image", "image", True, "Лучшее качество интерьеров. Через туннель"),
        ("flux", "Flux (Black Forest Labs)", "image", True, "Реалистичные фото. Через туннель"),
        ("yandexart", "YandexART", "image", False, "Яндекс Облако, данные в РФ. Запасной"),
    ]
    return [
        Provider(key=k, title=t, kind=kind, abroad=a, has_key=ai.has_key(k, value), note=n)
        for k, t, kind, a, n in rows
    ]


async def _out(db: DbSession, value: ai.AiSettings | None = None) -> AiOut:
    value = value or await ai.load(db)
    s = get_settings()
    llm, img = ai.llm_chain(value), ai.image_chain(value)
    return AiOut(
        settings=value,
        providers=_providers(value),
        llm_active=llm[0] if llm else None,
        image_active=img[0] if img else None,
        openai_base_url=ai.openai_base(value),
        openai_key_hint=ai.key_hint(value),
        tunnel_from_admin=bool(value._tunnel.base_url or value._tunnel.key),
        flux_base_url=s.flux_base_url,
        images_month=await limits.images_used(db),
    )


@router.get("/admin/ai", response_model=AiOut, summary="Нейросети платформы")
async def get_ai(current: PlatformAdmin, db: DbSession) -> AiOut:
    return await _out(db)


@router.put("/admin/ai", response_model=AiOut, summary="Выбрать нейросети и версии моделей")
async def put_ai(
    body: ai.AiSettings, current: PlatformAdmin, request: Request, db: DbSession
) -> AiOut:
    old = await ai.load(db)
    await ai.save(db, body)
    body._tunnel = old._tunnel
    audit(
        db,
        entity_type="site_setting",
        entity_id=None,
        action="ai_changed",
        actor_id=current.user.id,
        ip=client_ip(request),
        old=old.model_dump(),
        new=body.model_dump(),
    )
    await db.commit()
    return await _out(db, body)


class TunnelIn(BaseModel):
    # Пусто — берём OPENAI_BASE_URL из настроек сервера.
    base_url: str | None = Field(default=None, max_length=300, pattern=r"^https://[^\s]+$")
    key: str | None = Field(default=None, min_length=8, max_length=300, pattern=r"^\S+$")
    clear_key: bool = False


@router.put("/admin/ai/tunnel", response_model=AiOut, summary="Адрес и ключ туннеля OpenAI")
async def put_tunnel(
    body: TunnelIn, current: PlatformAdmin, request: Request, db: DbSession
) -> AiOut:
    await ai.save_tunnel(db, body.base_url, body.key, body.clear_key)
    # В журнал — только факт смены, без ключа.
    audit(
        db,
        entity_type="site_setting",
        entity_id=None,
        action="ai_tunnel_changed",
        actor_id=current.user.id,
        ip=client_ip(request),
        new={"base_url": body.base_url, "key_changed": bool(body.key) or body.clear_key},
    )
    await db.commit()
    return await _out(db)


class CheckOut(BaseModel):
    ok: bool
    message: str
    image_models: list[str] = []
    models_total: int = 0
    model_found: bool | None = None


IMAGE_HINTS = ("image", "dall-e", "flux", "imagen", "seedream", "recraft", "ideogram")


@router.post("/admin/ai/check", response_model=CheckOut, summary="Проверить туннель OpenAI")
async def check_tunnel(current: PlatformAdmin, db: DbSession) -> CheckOut:
    """Спрашивает у туннеля список моделей: виден ли ключ и есть ли модели для картинок.
    Картинку не заказывает — проверка бесплатная."""
    value = await ai.load(db)
    key = ai.openai_key(value)
    if not key:
        return CheckOut(ok=False, message="Ключ не задан")
    return await models_check(
        ai.openai_base(value), key, value.openai_model, chat_model=value.tunnel_chat_model
    )


async def models_check(
    base: str,
    key: str,
    model: str,
    transport: httpx.AsyncBaseTransport | None = None,
    chat_model: str | None = None,
) -> CheckOut:
    try:
        async with httpx.AsyncClient(timeout=20, transport=transport) as client:
            resp = await client.get(f"{base}/models", headers={"Authorization": f"Bearer {key}"})
    except httpx.HTTPError as exc:
        return CheckOut(ok=False, message=f"Туннель не отвечает: {type(exc).__name__}")
    if resp.status_code in (401, 403):
        return CheckOut(ok=False, message="Туннель не принял ключ")
    if resp.status_code >= 400:
        return CheckOut(ok=False, message=f"Туннель ответил ошибкой {resp.status_code}")
    try:
        ids = sorted({str(m["id"]) for m in resp.json().get("data", [])})
    except (ValueError, KeyError, TypeError, AttributeError):
        return CheckOut(ok=False, message="Туннель ответил не в формате OpenAI")
    images = [m for m in ids if any(h in m.lower() for h in IMAGE_HINTS)]
    found = model in ids
    if found:
        msg = f"Ключ работает, модель {model} доступна."
    elif images:
        msg = f"Ключ работает, но {model} нет. Доступны для картинок: {', '.join(images[:10])}."
    else:
        msg = "Ключ работает, но моделей для картинок у туннеля нет — рисовать будет YandexART."
    if chat_model:
        msg += (
            f" Модель чата {chat_model} доступна."
            if chat_model in ids
            else f" Модели чата {chat_model} у туннеля нет — впишите другую."
        )
    return CheckOut(
        ok=True,
        message=msg,
        image_models=images[:30],
        models_total=len(ids),
        model_found=found,
    )


# Мира-помощник на всех страницах живёт рядом с нейросетями: те же модели и ключи.
from app.modules.helper.router import router as _helper_router  # noqa: E402

router.include_router(_helper_router)
