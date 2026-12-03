"""Подключение к контент-заводу (AI Video Studio на n8n).

Адрес и ключ задаются в админке → «Контент-завод» и хранятся в базе: ключ — только
зашифрованным. Если в админке ничего не задано, берутся CONTENT_FACTORY_URL и
CONTENT_FACTORY_KEY из .env. Ключ создаёт сама платформа; заводу передаётся только его
отпечаток (sha256), поэтому сам ключ никуда не пересылается.
"""

import base64
import hashlib
import secrets
from dataclasses import dataclass

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import SiteSetting

KEY = "content_factory"
DEFAULT_URL = "https://n8n.re-mont.store/webhook/moonra"


@dataclass
class Conn:
    url: str
    key: str | None

    @property
    def fingerprint(self) -> str | None:
        return fingerprint(self.key) if self.key else None


def fingerprint(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()


def new_key() -> str:
    return "mf_" + secrets.token_urlsafe(32)


def _fernet() -> Fernet:
    raw = hashlib.sha256(("content-factory:" + get_settings().jwt_secret).encode()).digest()
    return Fernet(base64.urlsafe_b64encode(raw))


async def _row(db: AsyncSession) -> dict:
    row = await db.get(SiteSetting, KEY)
    return dict(row.value) if row is not None and isinstance(row.value, dict) else {}


async def load(db: AsyncSession) -> Conn | None:
    """Действующее подключение или None, если завод не подключён."""
    value = await _row(db)
    key = None
    if value.get("key_enc"):
        try:
            key = _fernet().decrypt(str(value["key_enc"]).encode()).decode()
        except InvalidToken:
            key = None  # сменили JWT_SECRET — ключ нужно создать заново
    s = get_settings()
    url = value.get("url") or s.content_factory_url
    key = key or s.content_factory_key
    if not url or value.get("off"):
        return None
    return Conn(url=str(url).rstrip("/"), key=key)


async def save(
    db: AsyncSession, *, url: str | None = None, key: str | None = None, off: bool | None = None
) -> None:
    row = await db.get(SiteSetting, KEY)
    value = await _row(db)
    if url is not None:
        value["url"] = url.rstrip("/") or None
    if key is not None:
        value["key_enc"] = _fernet().encrypt(key.encode()).decode()
    if off is not None:
        value["off"] = off
    if row is None:
        db.add(SiteSetting(key=KEY, value=value))
    else:
        row.value = value


async def admin_url(db: AsyncSession) -> str | None:
    return (await _row(db)).get("url")


async def brand(db: AsyncSession, *, small: bool = False) -> dict[str, object] | None:
    """Логотип и заставка текущего фирменного стиля (админка → «Фирменный стиль») для роликов.

    Картинки лежат на сайте (web/public/brand/<стиль>/video-*.png), завод забирает их сам.
    small — маленький логотип без заставки (ролики заказчиков по дизайн-проекту).
    """
    from app.modules.site.router import _brand

    base = get_settings().public_base_url.rstrip("/")
    if not base.startswith("https://"):
        return None
    key = await _brand(db)
    root = f"{base}/brand/{key}"
    return {
        "key": key,
        "logo": f"{root}/video-logo.png",
        "end_v": None if small else f"{root}/video-end-v.png",
        "end_h": None if small else f"{root}/video-end-h.png",
        "small": small,
    }
