"""Админка → «Нейросети»: кто отвечает в чате и кто рисует картинки, какие версии моделей.

Ключи здесь не показываются и не меняются — только видно, задан ли ключ на сервере.
"""

from fastapi import APIRouter, Request
from pydantic import BaseModel

from app.core.audit import audit
from app.core.config import get_settings
from app.core.deps import DbSession, PlatformAdmin, client_ip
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
    flux_base_url: str


def _providers() -> list[Provider]:
    rows = [
        ("yandexgpt", "YandexGPT", "llm", False, "Яндекс Облако, данные в РФ"),
        ("gigachat", "GigaChat", "llm", False, "Сбер, данные в РФ"),
        ("openai", "OpenAI gpt-image", "image", True, "Лучшее качество интерьеров. Через туннель"),
        ("flux", "Flux (Black Forest Labs)", "image", True, "Реалистичные фото. Через туннель"),
        ("yandexart", "YandexART", "image", False, "Яндекс Облако, данные в РФ. Запасной"),
    ]
    return [
        Provider(key=k, title=t, kind=kind, abroad=a, has_key=ai.has_key(k), note=n)
        for k, t, kind, a, n in rows
    ]


async def _out(db: DbSession, value: ai.AiSettings | None = None) -> AiOut:
    value = value or await ai.load(db)
    s = get_settings()
    llm, img = ai.llm_chain(value), ai.image_chain(value)
    return AiOut(
        settings=value,
        providers=_providers(),
        llm_active=llm[0] if llm else None,
        image_active=img[0] if img else None,
        openai_base_url=s.openai_base_url,
        flux_base_url=s.flux_base_url,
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
