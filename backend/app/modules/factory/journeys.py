"""Готовые промо-ролики «Путь клиента по тарифам» из своих кадров.

Кадры — экраны moonra на примере квартиры 54,3 м² с плашкой «Пример», лежат на сайте
(web/public/promo/put-klienta/<id>/{v,h}/NN.jpg). Сценарий и озвучка фиксированы
(journeys.json): завод не придумывает текст и не рисует картинки, а собирает ролик из кадров
с плавным приближением, озвучкой и субтитрами. Исходники кадров и сценариев —
/mnt/project-files/marketing/promo-put-klienta-2026-12/.

Выключатель — в той же вкладке «Контент-завод» (site_settings.factory_journeys).
"""

import json
from functools import cache
from pathlib import Path
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import SiteSetting

SETTING = "factory_journeys"
ROOT = "/promo/put-klienta"


@cache
def all_journeys() -> list[dict[str, Any]]:
    path = Path(__file__).with_name("journeys.json")
    return json.loads(path.read_text(encoding="utf-8"))


def find(journey_id: str) -> dict[str, Any] | None:
    return next((j for j in all_journeys() if j["id"] == journey_id), None)


def frame_path(journey_id: str, fmt: str, n: str) -> str:
    return f"{ROOT}/{journey_id.lower()}/{fmt}/{n}.jpg"


async def enabled(db: AsyncSession) -> bool:
    row = await db.get(SiteSetting, SETTING)
    return True if row is None else bool(row.value)


async def set_enabled(db: AsyncSession, on: bool) -> None:
    row = await db.get(SiteSetting, SETTING)
    if row is None:
        db.add(SiteSetting(key=SETTING, value=on))
    else:
        row.value = on


def brief(j: dict[str, Any], *, horizontal: bool) -> dict[str, Any] | None:
    """Кадры и текст для завода. None — у сайта нет https-адреса, завод кадры не заберёт."""
    base = get_settings().public_base_url.rstrip("/")
    if not base.startswith("https://"):
        return None
    fmt = "h" if horizontal else "v"
    return {
        "frames": [
            {"url": base + frame_path(j["id"], fmt, f["n"]), "dur": f["dur"]} for f in j["frames"]
        ],
        "narration": j["narration"],
        "title": j["title"],
        "caption": j["caption"],
        "hashtags": j["hashtags"],
    }
