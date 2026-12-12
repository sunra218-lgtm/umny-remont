"""Письма магазинам: настройки, очередь отправки с лимитом в день и отметка ответов.

Это адресные деловые письма конкретным магазинам о партнёрстве, а не рассылка:
каждому магазину — своё письмо, отправка по одному, с паузами, не больше 10 в день
и только в рабочее время. Так письма не попадают в спам, а ящик не блокируют.

Пароль приложения от ящика вводится в админке и хранится только зашифрованным
(ключ выводится из JWT_SECRET), наружу из API не отдаётся.
"""

import base64
import hashlib
import json
import logging
import re
from datetime import datetime, timedelta
from email.message import EmailMessage, Message
from email.utils import formataddr, formatdate, getaddresses, make_msgid, parseaddr
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.security import utcnow
from app.models import SiteSetting, StoreLetter
from app.modules.notifications.service import MSK
from app.modules.store_mail.mailer import Account, MailError, get_mailer

log = logging.getLogger("umny.store_mail")

KEY = "store_mail"
SEED = Path(__file__).resolve().parents[2] / "seed_data" / "store_letters.json"

STATUSES = {
    "new": "не отправлено",
    "queued": "в очереди",
    "sent": "отправлено",
    "replied": "ответили",
    "interested": "интересно",
    "declined": "отказ",
    "failed": "не доставлено",
    "manual": "написали через сайт",
    "skip": "не писать",
}
# Ответ на письмо сам переводит «отправлено» в «ответили»; решения админа не трогает.
WAITING_REPLY = ("sent",)
# Общие почтовые домены: совпадение домена отправителя с ними ничего не значит.
PUBLIC_DOMAINS = {
    "gmail.com",
    "yandex.ru",
    "ya.ru",
    "mail.ru",
    "bk.ru",
    "list.ru",
    "inbox.ru",
    "rambler.ru",
    "outlook.com",
    "hotmail.com",
    "icloud.com",
    "yahoo.com",
}
WORK_HOURS = (10, 18)  # по Москве
ERROR_PAUSE = timedelta(minutes=30)


class MailSettings(BaseModel):
    """То, что видно и меняется в админке. Пароль сюда не входит."""

    on: bool = False
    login: str = Field(default="info@moonra.pro", max_length=254)
    from_name: str = Field(default="moonra", max_length=100)
    daily_limit: int = Field(default=7, ge=1, le=10)
    gap_minutes: int = Field(default=40, ge=10, le=240)
    weekdays_only: bool = True
    check_replies: bool = True
    # Подпись под письмом: русская и английская (для магазинов ОАЭ).
    signature_ru: str = Field(
        default=(
            "С уважением,\nАрсен Мовсесян, ИП Мовсесян Арсен Альбертович, основатель moonra.pro\n"
            "Телефон: +7 993 357-34-52 · Почта: info@moonra.pro\nhttps://moonra.pro"
        ),
        max_length=1000,
    )
    signature_en: str = Field(
        default=(
            "Best regards,\nArsen Movsesyan, founder, moonra.pro\n"
            "+7 993 357-34-52 · info@moonra.pro\nhttps://moonra.pro"
        ),
        max_length=1000,
    )


class Loaded(BaseModel):
    settings: MailSettings
    password: str | None = None
    # Последний сбой ящика (не пустил, нет связи): отправка встаёт на паузу.
    last_error: str | None = None
    last_error_at: datetime | None = None

    def account(self) -> Account | None:
        if not self.settings.login or not self.password:
            return None
        return Account(self.settings.login, self.password)


def _fernet() -> Fernet:
    raw = hashlib.sha256(("store-mail:" + get_settings().jwt_secret).encode()).digest()
    return Fernet(base64.urlsafe_b64encode(raw))


async def load(db: AsyncSession) -> Loaded:
    row = await db.get(SiteSetting, KEY)
    raw = dict(row.value) if row is not None and isinstance(row.value, dict) else {}
    fields = {k: v for k, v in raw.items() if k in MailSettings.model_fields}
    try:
        settings = MailSettings(**fields)
    except ValueError:
        settings = MailSettings()
    password = None
    if raw.get("password_enc"):
        try:
            password = _fernet().decrypt(str(raw["password_enc"]).encode()).decode()
        except InvalidToken:
            password = None  # сменили JWT_SECRET — пароль нужно ввести заново
    err_at = raw.get("last_error_at")
    return Loaded(
        settings=settings,
        password=password,
        last_error=raw.get("last_error"),
        last_error_at=datetime.fromisoformat(err_at) if err_at else None,
    )


async def set_error(db: AsyncSession, text: str | None, now: datetime | None = None) -> None:
    row = await db.get(SiteSetting, KEY)
    value = dict(row.value) if row is not None and isinstance(row.value, dict) else {}
    if text:
        value.update(last_error=text, last_error_at=(now or utcnow()).isoformat())
    else:
        value.pop("last_error", None)
        value.pop("last_error_at", None)
    if row is None:
        db.add(SiteSetting(key=KEY, value=value))
    else:
        row.value = value


async def save(
    db: AsyncSession, settings: MailSettings, password: str | None = None, clear: bool = False
) -> None:
    row = await db.get(SiteSetting, KEY)
    old = dict(row.value) if row is not None and isinstance(row.value, dict) else {}
    value = {**old, **settings.model_dump()}
    if clear:
        value.pop("password_enc", None)
    elif password:
        value["password_enc"] = _fernet().encrypt(password.encode()).decode()
    if row is None:
        db.add(SiteSetting(key=KEY, value=value))
    else:
        row.value = value


INFO_FIELDS = (("known", "Что известно"), ("feed", "Фид / API"), ("ask", "Что просим"))


async def ensure_seeded(db: AsyncSession) -> None:
    """Первый раз загружаем магазины и письма из подготовленного списка."""
    if await db.scalar(select(func.count()).select_from(StoreLetter)):
        return
    for item in json.loads(SEED.read_text(encoding="utf-8")):
        info = "\n".join(
            f"{label}: {item[k]}" for k, label in INFO_FIELDS if item.get(k) and item[k] != "—"
        )
        db.add(
            StoreLetter(
                num=item["num"],
                name=item["name"],
                category=item["category"],
                market=item["market"],
                contact_hint=item["contact_hint"],
                info=info,
                priority=item["priority"],
                email=item.get("email") or None,
                lang=item["lang"],
                subject=item["subject"],
                body=item["body"],
                # Без письма (Shopee, Lazada, Amazon) — регистрация на сайте, писать не нужно.
                status="new" if item["body"] else "skip",
            )
        )
    await db.flush()


def render(letter: StoreLetter, settings: MailSettings) -> str:
    signature = settings.signature_en if letter.lang == "en" else settings.signature_ru
    return f"{letter.body.rstrip()}\n\n{signature.strip()}\n"


def build_message(letter: StoreLetter, settings: MailSettings, to: str) -> EmailMessage:
    msg = EmailMessage()
    msg["From"] = formataddr((settings.from_name, settings.login))
    msg["To"] = to
    msg["Subject"] = letter.subject
    msg["Date"] = formatdate(localtime=False)
    domain = settings.login.rsplit("@", 1)[-1] or "moonra.pro"
    msg["Message-ID"] = make_msgid(domain=domain)
    msg.set_content(render(letter, settings))
    return msg


def _today_start(now: datetime) -> datetime:
    local = now.astimezone(MSK)
    return local.replace(hour=0, minute=0, second=0, microsecond=0)


async def sent_today(db: AsyncSession, now: datetime) -> int:
    return int(
        await db.scalar(
            select(func.count())
            .select_from(StoreLetter)
            .where(StoreLetter.sent_at >= _today_start(now))
        )
        or 0
    )


def window_reason(settings: MailSettings, now: datetime) -> str | None:
    """Почему сейчас не отправляем (None — можно)."""
    local = now.astimezone(MSK)
    if settings.weekdays_only and local.weekday() >= 5:
        return "выходной — письма уйдут в понедельник"
    if not WORK_HOURS[0] <= local.hour < WORK_HOURS[1]:
        return f"письма уходят с {WORK_HOURS[0]}:00 до {WORK_HOURS[1]}:00 по Москве"
    return None


def _gap(settings: MailSettings, last: StoreLetter) -> timedelta:
    # Паузы немного разные, чтобы письма не уходили как по часам.
    jitter = int(hashlib.sha256(str(last.id).encode()).hexdigest(), 16) % 15
    return timedelta(minutes=settings.gap_minutes + jitter)


async def next_send_at(db: AsyncSession, settings: MailSettings, now: datetime) -> datetime | None:
    last = await db.scalar(
        select(StoreLetter)
        .where(StoreLetter.sent_at.is_not(None))
        .order_by(StoreLetter.sent_at.desc())
        .limit(1)
    )
    if last is None or last.sent_at is None:
        return None
    at = last.sent_at + _gap(settings, last)
    return at if at > now else None


async def send_next(db: AsyncSession, now: datetime | None = None) -> int:
    """Фоновая задача: отправить одно письмо из очереди, если пора. Возвращает 0 или 1."""
    now = now or utcnow()
    loaded = await load(db)
    s = loaded.settings
    account = loaded.account()
    if not s.on or account is None or window_reason(s, now):
        return 0
    if await sent_today(db, now) >= s.daily_limit:
        return 0
    if await next_send_at(db, s, now):
        return 0
    if loaded.last_error_at and now - loaded.last_error_at < ERROR_PAUSE:
        return 0
    letter = await db.scalar(
        select(StoreLetter)
        .where(StoreLetter.status == "queued", StoreLetter.email.is_not(None))
        .order_by(StoreLetter.priority, StoreLetter.queued_at, StoreLetter.num)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if letter is None or not letter.email:
        return 0
    msg = build_message(letter, s, letter.email)
    try:
        await get_mailer().send(account, msg)
    except MailError as err:
        if err.recipient:
            letter.status = "failed"
            letter.error = str(err)
        else:
            # Ящик не пустил или нет связи: письмо остаётся в очереди, отправка на паузе.
            await set_error(db, str(err), now)
        await db.commit()
        log.warning("Письмо магазину %s не отправлено: %s", letter.name, err)
        return 0
    letter.status = "sent"
    letter.sent_at = now
    letter.message_id = str(msg["Message-ID"])
    letter.error = None
    if loaded.last_error:
        await set_error(db, None)
    await db.commit()
    return 1


async def send_test(db: AsyncSession, letter: StoreLetter) -> str:
    """Письмо магазина — себе же на ящик, посмотреть, как оно выглядит у получателя."""
    loaded = await load(db)
    account = loaded.account()
    if account is None:
        raise MailError("Сначала введите адрес и пароль приложения и сохраните.")
    await get_mailer().send(account, build_message(letter, loaded.settings, loaded.settings.login))
    return loaded.settings.login


def _text_of(msg: Message) -> str:
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain" and not part.get_filename():
                payload = part.get_payload(decode=True)
                if isinstance(payload, bytes):
                    return payload.decode(part.get_content_charset() or "utf-8", "replace")
        for part in msg.walk():
            if part.get_content_type() == "text/html":
                payload = part.get_payload(decode=True)
                if isinstance(payload, bytes):
                    html = payload.decode(part.get_content_charset() or "utf-8", "replace")
                    return re.sub(r"<[^>]+>", " ", html)
        return ""
    payload = msg.get_payload(decode=True)
    if isinstance(payload, bytes):
        return payload.decode(msg.get_content_charset() or "utf-8", "replace")
    return str(msg.get_payload())


def _decode(value: str | None) -> str:
    from email.header import decode_header, make_header

    if not value:
        return ""
    try:
        return str(make_header(decode_header(value)))
    except Exception:
        return value


def _clean_reply(text: str) -> str:
    """Только новый текст ответа, без нашего письма в цитате."""
    lines: list[str] = []
    for line in text.replace("\r\n", "\n").split("\n"):
        stripped = line.strip()
        if stripped.startswith(">"):
            break
        if re.match(r"^(\d{1,2}[./]\d{1,2}[./]\d{2,4}|On .+wrote:|.+ пишет:|.+ написал)", stripped):
            break
        if stripped.startswith("-----Original Message") or stripped.startswith("-----Исходное"):
            break
        lines.append(line)
    out = "\n".join(lines).strip()
    out = re.sub(r"\n{3,}", "\n\n", out)
    return out[:3000]


def _domain(address: str) -> str:
    return address.rsplit("@", 1)[-1].lower() if "@" in address else ""


async def check_replies(db: AsyncSession, now: datetime | None = None) -> int:
    """Фоновая задача: прочитать входящие и отметить магазины, которые ответили.
    Возвращает, сколько писем отмечено."""
    now = now or utcnow()
    loaded = await load(db)
    s = loaded.settings
    account = loaded.account()
    if not s.on or not s.check_replies or account is None:
        return 0
    waiting = list(
        (
            await db.scalars(
                select(StoreLetter).where(
                    StoreLetter.status.in_(WAITING_REPLY), StoreLetter.sent_at.is_not(None)
                )
            )
        ).all()
    )
    if not waiting:
        return 0
    since = min(x.sent_at for x in waiting if x.sent_at).astimezone(MSK).date() - timedelta(days=1)
    try:
        inbox = await get_mailer().inbox_since(account, since)
    except MailError as err:
        log.warning("Не удалось прочитать входящие: %s", err)
        return 0
    by_id = {x.message_id: x for x in waiting if x.message_id}
    marked = 0
    own = s.login.lower()
    for msg in inbox:
        sender_name, sender = parseaddr(str(msg.get("From", "")))
        sender = sender.lower()
        if not sender or sender == own:
            continue
        refs = " ".join(str(msg.get(h, "")) for h in ("In-Reply-To", "References"))
        text = _text_of(msg)
        bounce = sender.startswith(("mailer-daemon", "postmaster")) or "mailer-daemon" in sender
        letter: StoreLetter | None = None
        for mid, cand in by_id.items():
            if mid in refs or (bounce and mid in text):
                letter = cand
                break
        if letter is None and not bounce:
            for cand in waiting:
                email_ = (cand.email or "").lower()
                if not email_:
                    continue
                d = _domain(email_)
                if sender == email_ or (d and d not in PUBLIC_DOMAINS and _domain(sender) == d):
                    letter = cand
                    break
        if letter is None:
            continue
        if bounce:
            if letter.status == "sent":
                letter.status = "failed"
                letter.error = "Письмо не доставлено: почта магазина его вернула. Проверьте адрес."
                marked += 1
            continue
        if letter.status not in WAITING_REPLY:
            continue
        letter.status = "replied"
        letter.replied_at = now
        name = _decode(sender_name)
        letter.reply_from = f"{name} <{sender}>" if name else sender
        letter.reply_subject = _decode(str(msg.get("Subject", "")))[:500]
        letter.reply_text = _clean_reply(text)
        marked += 1
    await db.commit()
    return marked


def valid_email(value: str) -> bool:
    addrs = getaddresses([value])
    return (
        len(addrs) == 1
        and re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", addrs[0][1] or "") is not None
        and addrs[0][1] == value
    )
