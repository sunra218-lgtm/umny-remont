"""Заявки с публичного сайта (заказчики, бригады, партнёры, инвесторы).

Форма работает без входа. Заявка сохраняется в базе и, если настроено, сразу уходит
в CRM (вебхук) и в Telegram-чат менеджеров. Скрытое поле ``website`` — ловушка для ботов:
человек его не видит, бот заполняет; такую заявку молча не сохраняем.
"""

import logging
import uuid
from datetime import datetime
from typing import Any, Literal

import httpx
from fastapi import APIRouter, BackgroundTasks, Query, Request
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select

from app.core.config import get_settings
from app.core.deps import DbSession, PlatformAdmin, client_ip
from app.core.pagination import Page
from app.core.problems import Problem
from app.core.redis import get_redis
from app.core.security import utcnow
from app.core.validators import normalize_phone
from app.models import Lead
from app.modules.site.router import require_intake

log = logging.getLogger(__name__)

router = APIRouter(tags=["leads"])

Audience = Literal["client", "builder", "partner", "investor"]
Channel = Literal["telegram", "whatsapp", "call"]
Status = Literal["new", "in_work", "done", "spam"]

AUDIENCE_TITLE = {
    "client": "Заказчик",
    "builder": "Бригада / мастер",
    "partner": "Партнёр",
    "investor": "Инвестор",
}
CHANNEL_TITLE = {"telegram": "Telegram", "whatsapp": "WhatsApp", "call": "Звонок"}


class LeadIn(BaseModel):
    audience: Audience
    name: str = Field(min_length=1, max_length=100)
    phone: str = Field(max_length=30)
    channel: Channel = "call"
    company: str | None = Field(default=None, max_length=200)
    message: str | None = Field(default=None, max_length=2000)
    details: dict[str, Any] = Field(default_factory=dict)
    page: str | None = Field(default=None, max_length=200)
    consent: bool
    website: str | None = Field(default=None, max_length=200)

    @field_validator("name")
    @classmethod
    def _name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Укажите имя")
        return value

    @field_validator("phone")
    @classmethod
    def _phone(cls, value: str) -> str:
        return normalize_phone(value)

    @field_validator("details")
    @classmethod
    def _details(cls, value: dict[str, Any]) -> dict[str, Any]:
        # Расчёт калькулятора — небольшой словарь; большие вложения здесь не нужны.
        if len(str(value)) > 4000:
            raise ValueError("Слишком много данных в заявке")
        return value


class LeadAccepted(BaseModel):
    ok: bool = True


class LeadOut(BaseModel):
    id: uuid.UUID
    created_at: datetime
    audience: str
    name: str
    phone: str
    channel: str
    company: str | None
    message: str | None
    details: dict[str, Any]
    page: str | None
    status: str


class LeadStatusIn(BaseModel):
    status: Status


def _summary(lead: Lead) -> str:
    """Текст для Telegram. Серверы Telegram за границей, поэтому имя, телефон, компанию и
    комментарий сюда не кладём (152-ФЗ, локализация и трансграничная передача) — менеджер
    открывает их в админке. Остаются только аудитория, страница и параметры расчёта."""
    lines = [
        f"Новая заявка с сайта: {AUDIENCE_TITLE.get(lead.audience, lead.audience)}",
        f"Способ связи: {CHANNEL_TITLE.get(lead.channel, lead.channel)}",
    ]
    if lead.page:
        lines.append(f"Страница: {lead.page}")
    for key, value in (lead.details or {}).items():
        lines.append(f"{key}: {value}")
    lines.append("Имя и телефон — в админке, вкладка «Заявки с сайта».")
    return "\n".join(lines)


async def forward_lead(lead_id: uuid.UUID, payload: dict[str, Any], text: str) -> None:
    """Пересылает заявку в CRM и Telegram. Ошибка пересылки не теряет заявку: она уже в базе."""
    s = get_settings()
    async with httpx.AsyncClient(timeout=10) as client:
        if s.leads_webhook_url:
            try:
                await client.post(s.leads_webhook_url, json=payload)
            except httpx.HTTPError as exc:
                log.warning("Заявка %s не ушла в CRM: %s", lead_id, exc)
        if s.leads_telegram_bot_token and s.leads_telegram_chat_id:
            try:
                await client.post(
                    f"https://api.telegram.org/bot{s.leads_telegram_bot_token}/sendMessage",
                    json={"chat_id": s.leads_telegram_chat_id, "text": text},
                )
            except httpx.HTTPError as exc:
                log.warning("Заявка %s не ушла в Telegram: %s", lead_id, exc)


@router.post("/leads", response_model=LeadAccepted, status_code=201, summary="Заявка с сайта")
async def create_lead(
    body: LeadIn, request: Request, db: DbSession, tasks: BackgroundTasks
) -> LeadAccepted:
    if not body.consent:
        raise Problem(
            422,
            "consent-required",
            "Нужно согласие на обработку персональных данных",
            "Без согласия мы не можем сохранить телефон и перезвонить.",
        )
    await require_intake(db)
    if body.website:
        return LeadAccepted()
    s = get_settings()
    ip = client_ip(request)
    if ip and s.leads_per_ip_per_hour > 0:
        redis = get_redis()
        key = f"leads:ip:{ip}"
        count = await redis.incr(key)
        if count == 1:
            await redis.expire(key, 3600)
        if count > s.leads_per_ip_per_hour:
            raise Problem(
                429,
                "too-many-leads",
                "Слишком много заявок",
                "Мы уже получили ваши заявки и перезвоним. Попробуйте позже.",
            )
    lead = Lead(
        audience=body.audience,
        name=body.name,
        phone=body.phone,
        channel=body.channel,
        company=(body.company or "").strip() or None,
        message=(body.message or "").strip() or None,
        details=body.details,
        page=body.page,
        consent_version=s.consent_text_version,
        consent_at=utcnow(),
        ip=ip,
    )
    db.add(lead)
    await db.commit()
    if s.leads_webhook_url or (s.leads_telegram_bot_token and s.leads_telegram_chat_id):
        payload = LeadOut.model_validate(lead, from_attributes=True).model_dump(mode="json")
        tasks.add_task(forward_lead, lead.id, payload, _summary(lead))
    return LeadAccepted()


@router.get("/admin/leads", response_model=Page[LeadOut], summary="Заявки с сайта")
async def list_leads(
    _: PlatformAdmin,
    db: DbSession,
    audience: Audience | None = None,
    status: Status | None = None,
    cursor: uuid.UUID | None = None,
    limit: int = Query(default=50, ge=1, le=200),
) -> Page[LeadOut]:
    stmt = select(Lead)
    if audience:
        stmt = stmt.where(Lead.audience == audience)
    if status:
        stmt = stmt.where(Lead.status == status)
    if cursor is not None:
        stmt = stmt.where(Lead.id < cursor)
    rows = list((await db.execute(stmt.order_by(Lead.id.desc()).limit(limit + 1))).scalars())
    next_cursor = str(rows[limit - 1].id) if len(rows) > limit else None
    return Page(
        items=[LeadOut.model_validate(r, from_attributes=True) for r in rows[:limit]],
        next_cursor=next_cursor,
    )


@router.post("/admin/leads/{lead_id}/status", response_model=LeadOut, summary="Статус заявки")
async def set_lead_status(
    lead_id: uuid.UUID, body: LeadStatusIn, _: PlatformAdmin, db: DbSession
) -> LeadOut:
    lead = await db.get(Lead, lead_id)
    if lead is None:
        raise Problem(404, "not-found", "Заявка не найдена")
    lead.status = body.status
    await db.commit()
    await db.refresh(lead)
    return LeadOut.model_validate(lead, from_attributes=True)
