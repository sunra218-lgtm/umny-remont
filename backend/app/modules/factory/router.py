"""Админка → «Контент-завод»: подключение к заводу и рекламные ролики о платформе.

Ролики для заказчиков (по дизайн-проекту) заказываются на странице дизайна объекта, здесь —
реклама самой платформы: для заказчиков, бригад, партнёров и про приложение. Ролик сначала
проверяет владелец в Telegram-боте завода, и только принятый появляется здесь.
"""

import uuid
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core.audit import audit
from app.core.deps import DbSession, PlatformAdmin, client_ip
from app.core.problems import Problem
from app.core.security import utcnow
from app.models import PromoVideo
from app.modules.ai import llm
from app.modules.ai import settings as ai_settings
from app.modules.factory import client
from app.modules.factory import ideas as idea_ai
from app.modules.factory import settings as fs

router = APIRouter(tags=["factory"])

Audience = Literal["clients", "builders", "partners", "app"]
Lang = Literal["ru", "en", "kk", "uz", "vi", "id", "ms", "th", "ar"]
Orientation = Literal["vertical", "horizontal"]


class PromoOut(BaseModel):
    id: uuid.UUID
    audience: str
    lang: str
    market: str | None
    idea: str | None
    voice: bool
    orientation: str
    status: str
    video_url: str | None
    title: str | None
    caption: str | None
    hashtags: str | None
    requested_at: datetime


class FactoryOut(BaseModel):
    connected: bool
    url: str | None
    from_env: bool
    key_fingerprint: str | None  # отпечаток sha256 — не секрет, его вносят на завод
    default_url: str
    videos: list[PromoOut]


async def _out(db: DbSession) -> FactoryOut:
    conn = await fs.load(db)
    admin_url = await fs.admin_url(db)
    rows = (
        await db.execute(select(PromoVideo).order_by(PromoVideo.requested_at.desc()).limit(50))
    ).scalars()
    return FactoryOut(
        connected=bool(conn and conn.key),
        url=conn.url if conn else None,
        from_env=bool(conn and not admin_url),
        key_fingerprint=conn.fingerprint if conn else None,
        default_url=fs.DEFAULT_URL,
        videos=[PromoOut.model_validate(r, from_attributes=True) for r in rows],
    )


@router.get("/admin/factory", response_model=FactoryOut, summary="Контент-завод")
async def get_factory(current: PlatformAdmin, db: DbSession) -> FactoryOut:
    return await _out(db)


class ConnIn(BaseModel):
    url: str = Field(max_length=300, pattern=r"^https://[^\s]+$")
    new_key: bool = False


@router.put("/admin/factory", response_model=FactoryOut, summary="Адрес завода и новый ключ")
async def put_factory(
    body: ConnIn, current: PlatformAdmin, request: Request, db: DbSession
) -> FactoryOut:
    """Сохраняет адрес. С new_key=true платформа создаёт новый ключ: заводу передаётся только
    его отпечаток, прежний ключ после этого перестаёт работать."""
    conn = await fs.load(db)
    key = fs.new_key() if body.new_key or not (conn and conn.key) else None
    await fs.save(db, url=body.url, key=key, off=False)
    audit(
        db,
        entity_type="site_setting",
        entity_id=None,
        action="factory_changed",
        actor_id=current.user.id,
        ip=client_ip(request),
        new={"url": body.url, "key_changed": bool(key)},
    )
    await db.commit()
    return await _out(db)


class CheckOut(BaseModel):
    ok: bool
    message: str


@router.post("/admin/factory/check", response_model=CheckOut, summary="Проверить связь")
async def check(current: PlatformAdmin, db: DbSession) -> CheckOut:
    conn = await fs.load(db)
    if not conn or not conn.key:
        return CheckOut(
            ok=False, message="Завод не подключён: сохраните адрес, чтобы создать ключ."
        )
    ok, msg = await client.ping(conn)
    return CheckOut(ok=ok, message=msg)


class PromoIn(BaseModel):
    audience: Audience
    lang: Lang = "ru"
    market: str | None = Field(default=None, max_length=40)
    idea: str | None = Field(default=None, max_length=1000)
    voice: bool = True
    orientation: Orientation = "vertical"


@router.post("/admin/factory/videos", response_model=FactoryOut, summary="Заказать рекламный ролик")
async def order_promo(
    body: PromoIn, current: PlatformAdmin, request: Request, db: DbSession
) -> FactoryOut:
    conn = await fs.load(db)
    if not conn or not conn.key:
        raise Problem(409, "factory-off", "Контент-завод не подключён")
    brief = {
        "kind": "ad",
        "audience": body.audience,
        "lang": body.lang,
        "market": body.market,
        "idea": body.idea,
        "voice": body.voice,
        "orientation": body.orientation,
        "brand": await fs.brand(db),
    }
    try:
        job = await client.order(conn, brief)
    except Exception:  # noqa: BLE001
        raise Problem(502, "factory-failed", "Контент-завод не ответил, попробуйте позже") from None
    v = PromoVideo(
        audience=body.audience,
        lang=body.lang,
        market=body.market,
        idea=body.idea,
        voice=body.voice,
        orientation=body.orientation,
        job_id=job,
        status="processing",
        requested_at=utcnow(),
        created_by=current.user.id,
    )
    db.add(v)
    await db.flush()
    audit(
        db,
        entity_type="promo_video",
        entity_id=v.id,
        action="promo_ordered",
        actor_id=current.user.id,
        ip=client_ip(request),
        new=brief,
    )
    await db.commit()
    return await _out(db)


class IdeasIn(BaseModel):
    audience: Audience
    lang: Lang = "ru"
    market: str | None = Field(default=None, max_length=40)
    draft: str | None = Field(default=None, max_length=1000)
    voice: bool = True


class IdeasOut(BaseModel):
    ideas: list[idea_ai.Idea]
    by: str | None = None


@router.post(
    "/admin/factory/ideas", response_model=IdeasOut, summary="ИИ-помощник: идеи и описание ролика"
)
async def suggest_ideas(body: IdeasIn, current: PlatformAdmin, db: DbSession) -> IdeasOut:
    """Ничего не заказывает и не тратит бюджет завода: только текст для поля «Идея»."""
    ai = await ai_settings.load(db)
    try:
        out, by = await idea_ai.suggest(
            ai,
            body.audience,
            body.lang,
            body.market,
            (body.draft or "").strip() or None,
            voice=body.voice,
        )
    except llm.LlmError:
        raise Problem(
            503,
            "llm-off",
            "Нейросеть не подключена",
            "Включите языковую модель в админке → «Нейросети».",
        ) from None
    except idea_ai.IdeasError as exc:
        raise Problem(502, "ideas-failed", str(exc)) from None
    return IdeasOut(ideas=out, by=by)
