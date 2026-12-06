"""Потолок расхода на нейросети: картинки комнат и вопросы Мире.

Лимиты и выключатель — в админке «Нейросети» (AiSettings.limits_on и числа рядом).
Считаем по своим таблицам за скользящие 30 дней / сутки, без отдельного счётчика.
"""

import uuid
from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.problems import Problem
from app.core.security import utcnow
from app.models import DesignProject, DesignRender, MiraMessage
from app.modules.ai.settings import AiSettings


async def images_used(db: AsyncSession, object_id: uuid.UUID | None = None) -> int:
    since = utcnow() - timedelta(days=30)
    q = select(func.count(DesignRender.id)).where(
        DesignRender.created_at >= since, DesignRender.status != "failed"
    )
    if object_id is not None:
        q = q.join(DesignProject, DesignProject.id == DesignRender.project_id).where(
            DesignProject.object_id == object_id
        )
    return int((await db.execute(q)).scalar_one())


async def check_images(db: AsyncSession, ai: AiSettings, object_id: uuid.UUID, want: int) -> None:
    """Можно ли заказать ещё want картинок. Иначе — понятная ошибка 429."""
    if not ai.limits_on or want <= 0:
        return
    if await images_used(db) + want > ai.images_platform_month:
        raise Problem(
            429,
            "ai-limit-platform",
            "Картинки временно недоступны",
            "Достигнут месячный лимит платформы. Мы уже знаем, попробуйте позже.",
        )
    used = await images_used(db, object_id)
    if used + want > ai.images_per_object_month:
        left = max(ai.images_per_object_month - used, 0)
        raise Problem(
            429,
            "ai-limit-object",
            "Лимит картинок по объекту",
            f"За 30 дней можно нарисовать {ai.images_per_object_month} картинок, осталось {left}. "
            "Нарисуйте по одной комнате или напишите куратору.",
        )


async def check_mira(
    db: AsyncSession, ai: AiSettings, object_id: uuid.UUID, user_id: uuid.UUID
) -> None:
    if not ai.limits_on:
        return
    since = utcnow() - timedelta(days=1)
    n = (
        await db.execute(
            select(func.count(MiraMessage.id)).where(
                MiraMessage.object_id == object_id,
                MiraMessage.user_id == user_id,
                MiraMessage.role == "user",
                MiraMessage.created_at >= since,
            )
        )
    ).scalar_one()
    if int(n) >= ai.mira_per_user_day:
        raise Problem(
            429,
            "ai-limit-mira",
            "Мира отдыхает до завтра",
            f"За сутки можно задать {ai.mira_per_user_day} вопросов. Срочное — напишите куратору.",
        )
