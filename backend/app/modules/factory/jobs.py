"""Фоновая проверка рекламных роликов: раз в минуту спрашивает у завода статус."""

import logging
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import utcnow
from app.models import PromoVideo
from app.modules.factory import client
from app.modules.factory import settings as fs

log = logging.getLogger(__name__)

# Рекламу владелец принимает в Telegram — даём на это неделю.
PROMO_TIMEOUT = timedelta(days=7)
BATCH = 20


async def poll_promos(db: AsyncSession) -> int:
    conn = await fs.load(db)
    if not conn:
        return 0
    ready = 0
    rows = (
        await db.execute(select(PromoVideo).where(PromoVideo.status == "processing").limit(BATCH))
    ).scalars()
    now = utcnow()
    for v in list(rows):
        try:
            if now - v.requested_at > PROMO_TIMEOUT or not v.job_id:
                v.status = "failed"
            else:
                st = await client.status(conn, v.job_id)
                if st.status == "done" and st.video_url:
                    v.status, v.video_url = "done", st.video_url
                    v.title, v.caption, v.hashtags = st.title, st.caption, st.hashtags
                    ready += 1
                elif st.status == "failed":
                    v.status = "failed"
        except Exception as exc:  # noqa: BLE001
            log.warning("Рекламный ролик %s: %s", v.id, exc)
        await db.commit()
    return ready
