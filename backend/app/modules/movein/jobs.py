"""Фон «Заезжай и живи»: картинки комнат с мебелью. Рисует та же цепочка нейросетей, что
и картинки дизайна (админка → «Нейросети»)."""

import logging
from datetime import timedelta

import httpx
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ids import uuid7
from app.core.security import utcnow
from app.core.storage import get_storage
from app.models import MoveinRender
from app.modules.ai import images
from app.modules.ai import settings as ai_settings

log = logging.getLogger(__name__)

RENDER_TIMEOUT = timedelta(minutes=15)
BATCH = 5


async def process_movein_renders(db: AsyncSession) -> int:
    ai = await ai_settings.load(db)
    chain = ai_settings.image_chain(ai)
    if not chain:
        return 0
    done = 0
    rows = (
        await db.execute(
            select(MoveinRender)
            .where(MoveinRender.status.in_(["queued", "running"]))
            .order_by(MoveinRender.created_at)
            .limit(BATCH)
        )
    ).scalars()
    now = utcnow()
    for r in list(rows):
        try:
            image: bytes | None = None
            if now - r.updated_at > RENDER_TIMEOUT:
                r.status, r.error = "failed", "Нейросеть не успела нарисовать"
            elif r.status == "queued":
                image = await _start(r, chain, ai)
            elif r.operation_id:
                image = await images.poll(r.operation_id)
            if image is not None:
                key = f"movein/{r.kit_id}/{uuid7()}.jpg"
                await get_storage().put(key, image, "image/jpeg")
                r.storage_key, r.status = key, "done"
                done += 1
        except images.ImageError as exc:
            r.status, r.error = "failed", str(exc)[:300]
        except Exception as exc:  # noqa: BLE001 — сеть: попробуем на следующем круге
            log.warning("Картинка с мебелью %s: %s", r.id, exc)
        await db.commit()
    return done


async def _start(r: MoveinRender, chain: list[str], ai: ai_settings.AiSettings) -> bytes | None:
    last: Exception | None = None
    for provider in chain:
        try:
            started = await images.start(provider, r.prompt, r.id.int % 1_000_000, ai)
        except (images.ImageError, httpx.HTTPError) as exc:
            log.warning("Картинка с мебелью %s: %s отказал: %s", r.id, provider, exc)
            last = exc
            continue
        if started.image is not None:
            return started.image
        r.operation_id, r.status = started.op, "running"
        return None
    raise last or images.ImageError("Нет сервиса картинок")
