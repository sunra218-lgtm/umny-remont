"""Фоновая работа умного дизайна: картинки комнат (OpenAI / Flux / YandexART) и статус роликов."""

import logging
from datetime import timedelta

import httpx
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.ids import uuid7
from app.core.security import utcnow
from app.core.storage import get_storage
from app.models import DesignProject, DesignRender, DesignVideo
from app.modules.ai import images
from app.modules.ai import settings as ai_settings
from app.modules.factory import client as factory
from app.modules.factory import settings as factory_settings

log = logging.getLogger(__name__)

RENDER_TIMEOUT = timedelta(minutes=15)
VIDEO_TIMEOUT = timedelta(days=2)
BATCH = 10


async def process_renders(db: AsyncSession) -> int:
    """Запускает картинки в очереди и забирает готовые. Возвращает число готовых.

    Рисует первый сервис из цепочки (выбор администратора, затем запасной YandexART). Если
    сервис отказал по существу, картинку отдаём следующему; не осталось никого — «не получилось».
    """
    ai = await ai_settings.load(db)
    chain = ai_settings.image_chain(ai)
    if not chain:
        return 0
    done = 0
    rows = (
        await db.execute(
            select(DesignRender)
            .where(DesignRender.status.in_(["queued", "running"]))
            .order_by(DesignRender.created_at)
            .limit(BATCH)
        )
    ).scalars()
    now = utcnow()
    for r in list(rows):
        try:
            if now - r.updated_at > RENDER_TIMEOUT:
                r.status, r.error = "failed", "Нейросеть не успела нарисовать"
            elif r.status == "queued":
                started = await _start(r, chain, ai)
                if started is not None:
                    r.by_photo = started.by_photo
                    await _save(r, started.image)
                    done += 1
            elif r.operation_id:
                image = await images.poll(r.operation_id)
                if image is not None:
                    await _save(r, image)
                    done += 1
        except images.ImageError as exc:
            r.status, r.error = "failed", str(exc)[:300]
        except Exception as exc:  # noqa: BLE001 — сеть: попробуем на следующем круге
            log.warning("Картинка %s: %s", r.id, exc)
        await db.commit()
    return done


async def _start(
    r: DesignRender, chain: list[str], ai: ai_settings.AiSettings
) -> images.Started | None:
    """Первый сервис, который принял задание. Туннель лёг или ключ не подошёл — берём следующий."""
    last: Exception | None = None
    extra: dict[str, bytes] = {}
    base_key = (images.parse_brief(r.prompt) or {}).get("base_key")
    if base_key:
        try:  # общий вид комнаты — образец для другого ракурса
            extra["base"] = await get_storage().get(str(base_key))
        except Exception as exc:  # noqa: BLE001 — нет файла: рисуем ракурс без образца
            log.warning("Картинка %s: общий вид не прочитался: %s", r.id, exc)
    for provider in chain:
        try:
            started = await images.start(provider, r.prompt, r.id.int % 1_000_000, ai, **extra)
        except (images.ImageError, httpx.HTTPError) as exc:
            log.warning("Картинка %s: %s отказал: %s", r.id, provider, exc)
            last = exc
            continue
        if started.image is not None:
            return started
        r.operation_id, r.status = started.op, "running"
        return None
    raise last or images.ImageError("Нет сервиса картинок")


async def _save(r: DesignRender, image: bytes | None) -> None:
    if image is None:
        raise images.ImageError("Сервис не вернул картинку")
    key = f"renders/{r.project_id}/{uuid7()}.jpg"
    await get_storage().put(key, image, "image/jpeg")
    r.storage_key, r.status = key, "done"


async def poll_videos(db: AsyncSession) -> int:
    conn = await factory_settings.load(db)
    if conn is None:
        return 0
    ready = 0
    rows = (
        await db.execute(
            select(DesignProject).where(DesignProject.video_status == "processing").limit(BATCH)
        )
    ).scalars()
    now = utcnow()
    for p in list(rows):
        try:
            if p.video_requested_at and now - p.video_requested_at > VIDEO_TIMEOUT:
                p.video_status = "failed"
            elif p.video_job_id:
                st = await factory.status(conn, p.video_job_id)
                if st.status == "done" and st.video_url:
                    p.video_status, p.video_url = "done", st.video_url
                    ready += 1
                elif st.status == "failed":
                    p.video_status = "failed"
            if p.video_job_id and p.video_status != "processing":
                await db.execute(
                    update(DesignVideo)
                    .where(DesignVideo.job_id == p.video_job_id, DesignVideo.project_id == p.id)
                    .values(status=p.video_status, url=p.video_url)
                )
        except Exception as exc:  # noqa: BLE001
            log.warning("Ролик проекта %s: %s", p.id, exc)
        await db.commit()
    return ready


FEED_EVERY = timedelta(hours=24)


async def refresh_store_feeds(db: AsyncSession) -> int:
    """Раз в сутки обновляет цены и наличие из фидов магазинов. Возвращает число обновлённых."""
    from app.models import StoreFeed
    from app.modules.design import stores

    cutoff = utcnow() - FEED_EVERY
    feeds = (
        await db.execute(
            select(StoreFeed).where(
                StoreFeed.is_active.is_(True),
                StoreFeed.url.is_not(None),
                (StoreFeed.last_run_at.is_(None)) | (StoreFeed.last_run_at < cutoff),
            )
        )
    ).scalars()
    done = 0
    for feed in list(feeds):
        try:
            await stores.refresh_feed(db, feed)
            done += 1
        except stores.FeedError as exc:
            log.warning("Фид магазина %s не обновлён: %s", feed.code, exc)
        await db.commit()
    return done
