"""Картинки комнат. Кто рисует — выбирает администратор (админка → «Нейросети»):

* ``openai`` — OpenAI gpt-image (лучшее качество интерьеров). Адрес API настраивается
  (OPENAI_BASE_URL), чтобы ходить через API-туннель.
* ``flux`` — Flux от Black Forest Labs, тоже через настраиваемый адрес (FLUX_BASE_URL).
* ``yandexart`` — YandexART в Яндекс Облаке, запасной вариант внутри РФ.

В зарубежные сервисы уходит только обезличенное описание комнаты (см. privacy.py).
Номер задания хранится с приставкой сервиса: «ya:…», «flux:…»; OpenAI отдаёт картинку сразу.
"""

import base64
import json
from dataclasses import dataclass
from typing import Any

import httpx

from app.core.config import get_settings
from app.modules.ai import privacy
from app.modules.ai.settings import FOREIGN, AiSettings, openai_base, openai_key

ART_URL = "https://llm.api.cloud.yandex.net/foundationModels/v1/imageGenerationAsync"
OPERATIONS_URL = "https://llm.api.cloud.yandex.net:443/operations/"


class ImageError(Exception):
    """Сервис отказал по существу (цензура, неверная модель) — повтор не поможет."""


@dataclass
class Started:
    provider: str
    op: str | None = None
    image: bytes | None = None


def parse_brief(stored: str) -> dict[str, Any] | None:
    try:
        data = json.loads(stored)
    except ValueError:
        return None
    return data if isinstance(data, dict) and "room_type" in data else None


def prompt_for(provider: str, stored: str) -> str:
    brief = parse_brief(stored)
    if brief is None:
        # Старая запись (до обезличенных описаний) — только для YandexART.
        if provider in FOREIGN:
            raise ImageError("Описание устарело — нажмите «Нарисовать заново»")
        return stored[:500]
    return privacy.prompt_en(brief) if provider in FOREIGN else privacy.prompt_ru(brief)


def _yandex_headers() -> dict[str, str]:
    s = get_settings()
    return {"Authorization": f"Api-Key {s.yandex_api_key}", "x-folder-id": s.yandex_folder_id or ""}


async def _download(client: httpx.AsyncClient, url: str) -> bytes:
    if not url.startswith("https://"):
        raise ImageError("Сервис вернул небезопасную ссылку на картинку")
    resp = await client.get(url)
    resp.raise_for_status()
    return resp.content


async def start(
    provider: str,
    stored: str,
    seed: int,
    ai: AiSettings,
    transport: httpx.AsyncBaseTransport | None = None,
) -> Started:
    s = get_settings()
    prompt = prompt_for(provider, stored)
    if provider == "openai":
        async with httpx.AsyncClient(timeout=180, transport=transport) as client:
            resp = await client.post(
                f"{openai_base(ai)}/images/generations",
                json={
                    "model": ai.openai_model,
                    "prompt": prompt,
                    "size": "1536x1024",
                    "quality": ai.openai_quality,
                    "output_format": "jpeg",
                    "n": 1,
                },
                headers={"Authorization": f"Bearer {openai_key(ai)}"},
            )
            if resp.status_code == 400:
                raise ImageError(_error_text(resp))
            resp.raise_for_status()
            item = resp.json()["data"][0]
            if item.get("b64_json"):
                return Started(provider, image=base64.b64decode(item["b64_json"]))
            return Started(provider, image=await _download(client, str(item["url"])))
    if provider == "flux":
        async with httpx.AsyncClient(timeout=30, transport=transport) as client:
            resp = await client.post(
                f"{s.flux_base_url.rstrip('/')}/v1/{ai.flux_model}",
                json={
                    "prompt": prompt,
                    "width": 1440,
                    "height": 800,
                    "seed": seed,
                    "output_format": "jpeg",
                    "prompt_upsampling": False,
                },
                headers={"x-key": s.flux_api_key or "", "accept": "application/json"},
            )
            if resp.status_code in (400, 404, 422):
                raise ImageError(_error_text(resp))
            resp.raise_for_status()
            return Started(provider, op=f"flux:{resp.json()['id']}")
    if provider == "yandexart":
        body = {
            "modelUri": f"art://{s.yandex_folder_id}/yandex-art/latest",
            "generationOptions": {
                "seed": str(seed),
                "aspectRatio": {"widthRatio": "16", "heightRatio": "9"},
            },
            "messages": [{"weight": "1", "text": prompt}],
        }
        async with httpx.AsyncClient(timeout=20, transport=transport) as client:
            resp = await client.post(ART_URL, json=body, headers=_yandex_headers())
            resp.raise_for_status()
            return Started(provider, op=f"ya:{resp.json()['id']}")
    raise ImageError(f"Неизвестный сервис картинок: {provider}")


async def poll(op: str, transport: httpx.AsyncBaseTransport | None = None) -> bytes | None:
    """Готовая картинка или None, если ещё рисуется."""
    s = get_settings()
    kind, _, job = op.partition(":")
    if not job:  # номер без приставки — от YandexART, как было раньше
        kind, job = "ya", op
    async with httpx.AsyncClient(timeout=30, transport=transport) as client:
        if kind == "flux":
            resp = await client.get(
                f"{s.flux_base_url.rstrip('/')}/v1/get_result",
                params={"id": job},
                headers={"x-key": s.flux_api_key or "", "accept": "application/json"},
            )
            resp.raise_for_status()
            data = resp.json()
            status = str(data.get("status", ""))
            if status == "Ready":
                return await _download(client, str(data["result"]["sample"]))
            if status in ("Pending", "Processing", "Queued", ""):
                return None
            raise ImageError(f"Flux: {status}"[:300])
        resp = await client.get(OPERATIONS_URL + job, headers=_yandex_headers())
        resp.raise_for_status()
        data = resp.json()
        if not data.get("done"):
            return None
        if "error" in data:
            raise ImageError(str(data["error"].get("message", "ошибка нейросети"))[:300])
        return base64.b64decode(data["response"]["image"])


def _error_text(resp: httpx.Response) -> str:
    try:
        data = resp.json()
        msg = data.get("error", {}).get("message") if isinstance(data.get("error"), dict) else None
        msg = msg or data.get("detail") or data.get("error")
    except ValueError:
        msg = resp.text
    return f"Сервис отказал: {msg}"[:300]
