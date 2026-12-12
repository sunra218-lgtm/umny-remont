"""Админка → «Письма магазинам»: список магазинов с письмами, очередь отправки, настройки ящика.

Пароль приложения только принимается: наружу отдаём лишь признак «пароль введён».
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
from app.models import StoreLetter
from app.modules.store_mail import service as S
from app.modules.store_mail.mailer import MailError, get_mailer

router = APIRouter(tags=["store-mail"])
BASE = "/admin/store-mail"

Status = Literal[
    "new", "queued", "sent", "replied", "interested", "declined", "failed", "manual", "skip"
]


class SettingsOut(BaseModel):
    settings: S.MailSettings
    password_set: bool
    sent_today: int
    queued: int
    # Почему сейчас письма не уходят (пусто — уходят по очереди).
    pause_reason: str | None
    next_send_at: datetime | None
    last_error: str | None
    statuses: dict[str, str]


class SettingsIn(S.MailSettings):
    password: str | None = Field(default=None, max_length=100)
    clear_password: bool = False


class CheckOut(BaseModel):
    ok: bool
    text: str


class LetterOut(BaseModel):
    id: uuid.UUID
    num: int
    name: str
    category: str
    market: str
    contact_hint: str
    info: str
    priority: int
    email: str | None
    lang: str
    subject: str
    body: str
    preview: str
    status: str
    queued_at: datetime | None
    sent_at: datetime | None
    error: str | None
    replied_at: datetime | None
    reply_from: str | None
    reply_subject: str | None
    reply_text: str | None
    note: str | None


class LetterIn(BaseModel):
    email: str | None = Field(default=None, max_length=254)
    subject: str | None = Field(default=None, max_length=300)
    body: str | None = Field(default=None, max_length=20000)
    status: Status | None = None
    note: str | None = Field(default=None, max_length=5000)


async def _settings_out(db: DbSession) -> SettingsOut:
    loaded = await S.load(db)
    s = loaded.settings
    now = utcnow()
    queued = len(
        (await db.scalars(select(StoreLetter.id).where(StoreLetter.status == "queued"))).all()
    )
    today = await S.sent_today(db, now)
    reason: str | None = None
    if not s.on:
        reason = "отправка выключена"
    elif not loaded.password:
        reason = "не введён пароль приложения"
    elif not queued:
        reason = "очередь пуста"
    elif today >= s.daily_limit:
        reason = f"на сегодня отправлено {today} из {s.daily_limit} — остальные уйдут завтра"
    else:
        reason = S.window_reason(s, now)
    return SettingsOut(
        settings=s,
        password_set=bool(loaded.password),
        sent_today=today,
        queued=queued,
        pause_reason=reason,
        next_send_at=await S.next_send_at(db, s, now),
        last_error=loaded.last_error,
        statuses=S.STATUSES,
    )


def _out(letter: StoreLetter, settings: S.MailSettings) -> LetterOut:
    return LetterOut(
        **{k: getattr(letter, k) for k in LetterOut.model_fields if k != "preview"},
        preview=S.render(letter, settings) if letter.body else "",
    )


async def _letter(db: DbSession, letter_id: uuid.UUID) -> StoreLetter:
    letter = await db.get(StoreLetter, letter_id)
    if letter is None:
        raise Problem(404, "not-found", "Письмо не найдено")
    return letter


@router.get(f"{BASE}/settings", response_model=SettingsOut, summary="Настройки писем магазинам")
async def get_settings_(current: PlatformAdmin, db: DbSession) -> SettingsOut:
    return await _settings_out(db)


@router.put(f"{BASE}/settings", response_model=SettingsOut, summary="Сохранить настройки")
async def put_settings(
    body: SettingsIn, current: PlatformAdmin, request: Request, db: DbSession
) -> SettingsOut:
    old = (await S.load(db)).settings
    settings = S.MailSettings(**body.model_dump(include=set(S.MailSettings.model_fields)))
    settings.login = settings.login.strip().lower()
    password = (body.password or "").replace(" ", "").strip() or None
    await S.save(db, settings, password=password, clear=body.clear_password)
    if password or body.clear_password:
        await S.set_error(db, None)
    audit(
        db,
        entity_type="site_setting",
        entity_id=None,
        action="store_mail_changed",
        actor_id=current.id,
        ip=client_ip(request),
        old=old.model_dump(),
        new={**settings.model_dump(), "password_changed": bool(password) or body.clear_password},
    )
    await db.commit()
    return await _settings_out(db)


@router.post(f"{BASE}/check", response_model=CheckOut, summary="Проверить ящик")
async def check_mailbox(current: PlatformAdmin, db: DbSession) -> CheckOut:
    account = (await S.load(db)).account()
    if account is None:
        return CheckOut(ok=False, text="Сначала введите адрес и пароль приложения и сохраните.")
    try:
        await get_mailer().check(account)
    except MailError as err:
        return CheckOut(ok=False, text=str(err))
    await S.set_error(db, None)
    await db.commit()
    return CheckOut(ok=True, text="Ящик на связи: отправка и чтение ответов работают.")


@router.get(f"{BASE}/letters", response_model=list[LetterOut], summary="Магазины и письма")
async def list_letters(current: PlatformAdmin, db: DbSession) -> list[LetterOut]:
    await S.ensure_seeded(db)
    await db.commit()
    settings = (await S.load(db)).settings
    rows = (await db.scalars(select(StoreLetter).order_by(StoreLetter.num))).all()
    return [_out(x, settings) for x in rows]


@router.patch(f"{BASE}/letters/{{letter_id}}", response_model=LetterOut, summary="Изменить письмо")
async def patch_letter(
    letter_id: uuid.UUID, body: LetterIn, current: PlatformAdmin, db: DbSession
) -> LetterOut:
    letter = await _letter(db, letter_id)
    data = body.model_dump(exclude_unset=True)
    if "email" in data:
        email_ = (data["email"] or "").strip().lower() or None
        if email_ and not S.valid_email(email_):
            raise Problem(422, "bad-email", "Похоже, адрес почты с ошибкой")
        letter.email = email_
        if email_ is None and letter.status == "queued":
            letter.status = "new"
    for key in ("subject", "body", "note"):
        if key in data and data[key] is not None:
            setattr(letter, key, data[key])
    if data.get("status"):
        new = data["status"]
        if new == "queued":
            _can_queue(letter)
            letter.queued_at = utcnow()
            letter.error = None
        letter.status = new
    await db.commit()
    return _out(letter, (await S.load(db)).settings)


def _can_queue(letter: StoreLetter) -> None:
    if not letter.email:
        raise Problem(409, "no-email", "Сначала впишите адрес почты магазина")
    if not letter.body.strip() or not letter.subject.strip():
        raise Problem(409, "no-text", "У письма нет темы или текста")
    if letter.status not in ("new", "failed", "queued"):
        raise Problem(409, "already-sent", "Этому магазину письмо уже отправлено")


class QueueIn(BaseModel):
    ids: list[uuid.UUID] = Field(max_length=100)


class QueueOut(BaseModel):
    queued: int
    skipped: list[str]


@router.post(f"{BASE}/queue", response_model=QueueOut, summary="Поставить письма в очередь")
async def queue_letters(body: QueueIn, current: PlatformAdmin, db: DbSession) -> QueueOut:
    queued, skipped = 0, []
    now = utcnow()
    for letter_id in body.ids:
        letter = await db.get(StoreLetter, letter_id)
        if letter is None:
            continue
        try:
            _can_queue(letter)
        except Problem as p:
            skipped.append(f"{letter.name}: {p.title.lower()}")
            continue
        if letter.status != "queued":
            letter.status = "queued"
            letter.queued_at = now
            letter.error = None
            queued += 1
    await db.commit()
    return QueueOut(queued=queued, skipped=skipped)


@router.post(
    f"{BASE}/letters/{{letter_id}}/test", response_model=CheckOut, summary="Прислать письмо себе"
)
async def test_letter(letter_id: uuid.UUID, current: PlatformAdmin, db: DbSession) -> CheckOut:
    letter = await _letter(db, letter_id)
    if not letter.body:
        return CheckOut(ok=False, text="У этого магазина нет письма.")
    try:
        to = await S.send_test(db, letter)
    except MailError as err:
        return CheckOut(ok=False, text=str(err))
    return CheckOut(ok=True, text=f"Письмо отправлено вам на {to} — посмотрите, как оно выглядит.")


@router.post(f"{BASE}/check-replies", response_model=CheckOut, summary="Проверить ответы сейчас")
async def check_replies_now(current: PlatformAdmin, db: DbSession) -> CheckOut:
    loaded = await S.load(db)
    if loaded.account() is None:
        return CheckOut(ok=False, text="Сначала введите адрес и пароль приложения и сохраните.")
    if not loaded.settings.on:
        return CheckOut(ok=False, text="Сначала включите письма магазинам.")
    n = await S.check_replies(db)
    return CheckOut(ok=True, text=f"Новых ответов: {n}." if n else "Новых ответов нет.")
