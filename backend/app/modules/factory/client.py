"""Обмен с контент-заводом. Формат — docs/content-factory.md.

POST {url}/jobs        — заказ ролика, ответ {"id": "…"}
GET  {url}/jobs?id=…   — статус: {"status": "processing|done|failed", "video_url", "title",
                         "caption", "hashtags"}
GET  {url}/jobs?id=ping — проверка связи и ключа: {"status": "ok"}
"""

from dataclasses import dataclass
from typing import Any

import httpx

from app.modules.factory.settings import Conn


class FactoryError(Exception):
    pass


@dataclass
class JobState:
    status: str  # processing | done | failed
    video_url: str | None = None
    title: str | None = None
    caption: str | None = None
    hashtags: str | None = None


def _headers(conn: Conn) -> dict[str, str]:
    return {"Authorization": f"Bearer {conn.key}"} if conn.key else {}


async def order(
    conn: Conn, brief: dict[str, Any], transport: httpx.AsyncBaseTransport | None = None
) -> str:
    async with httpx.AsyncClient(timeout=30, transport=transport) as client:
        resp = await client.post(f"{conn.url}/jobs", json=brief, headers=_headers(conn))
        if resp.status_code in (401, 403):
            raise FactoryError("Завод не принял ключ")
        resp.raise_for_status()
        job = resp.json().get("id")
    if not job:
        raise FactoryError("Завод не вернул номер задания")
    return str(job)


def _text(value: object, limit: int) -> str | None:
    return str(value)[:limit] if value else None


async def status(
    conn: Conn, job_id: str, transport: httpx.AsyncBaseTransport | None = None
) -> JobState:
    async with httpx.AsyncClient(timeout=20, transport=transport) as client:
        resp = await client.get(f"{conn.url}/jobs", params={"id": job_id}, headers=_headers(conn))
        resp.raise_for_status()
        data = resp.json()
    state = str(data.get("status", "processing"))
    if state not in ("processing", "done", "failed"):
        state = "processing"
    video = data.get("video_url")
    # Плеер открывает ссылку напрямую — только https.
    if not (isinstance(video, str) and video.startswith("https://")):
        video = None
    return JobState(
        status=state,
        video_url=video,
        title=_text(data.get("title"), 255),
        caption=_text(data.get("caption"), 2000),
        hashtags=_text(data.get("hashtags"), 500),
    )


async def ping(conn: Conn, transport: httpx.AsyncBaseTransport | None = None) -> tuple[bool, str]:
    """Проверка связи без заказа ролика (бесплатно)."""
    try:
        async with httpx.AsyncClient(timeout=15, transport=transport) as client:
            resp = await client.get(
                f"{conn.url}/jobs", params={"id": "ping"}, headers=_headers(conn)
            )
    except httpx.HTTPError as exc:
        return False, f"Завод не отвечает: {type(exc).__name__}"
    if resp.status_code in (401, 403):
        return (
            False,
            "Завод отвечает, но не принял ключ. Проверьте, что отпечаток ключа внесён на завод.",
        )
    if resp.status_code == 404:
        return (
            False,
            "Адрес не найден: на заводе не установлен пакет moonra или процессы не опубликованы.",
        )
    if resp.status_code >= 400:
        return False, f"Завод ответил ошибкой {resp.status_code}"
    try:
        ok = resp.json().get("status") == "ok"
    except ValueError:
        ok = False
    if not ok:
        return False, "Завод ответил не в том формате. Возможно, адрес указан неверно."
    return True, "Связь есть, ключ принят."
