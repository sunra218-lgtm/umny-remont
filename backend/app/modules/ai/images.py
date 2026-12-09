"""Картинки комнат. Кто рисует — выбирает администратор (админка → «Нейросети»):

* ``openai`` — OpenAI gpt-image (лучшее качество интерьеров). Адрес API настраивается
  (OPENAI_BASE_URL), чтобы ходить через API-туннель.
* ``flux`` — Flux от Black Forest Labs, тоже через настраиваемый адрес (FLUX_BASE_URL).
* ``yandexart`` — YandexART в Яндекс Облаке, запасной вариант внутри РФ.

В зарубежные сервисы уходит только обезличенное описание комнаты (см. privacy.py).
Чтобы на картинке были именно выбранные пол, обои, плитка и дверь, OpenAI получает ещё и фото
этих товаров из каталога магазина (запрос /images/edits с картинками-образцами). Фото товаров —
не данные клиента. Не принял сервис фото — рисуем как раньше, по тексту.
Номер задания хранится с приставкой сервиса: «ya:…», «flux:…»; OpenAI отдаёт картинку сразу.
"""

import asyncio
import base64
import io
import ipaddress
import json
import logging
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

import httpx

from app.core.config import get_settings
from app.modules.ai import privacy
from app.modules.ai.settings import FOREIGN, AiSettings, openai_base, openai_key

log = logging.getLogger(__name__)

ART_URL = "https://llm.api.cloud.yandex.net/foundationModels/v1/imageGenerationAsync"
OPERATIONS_URL = "https://llm.api.cloud.yandex.net:443/operations/"


class ImageError(Exception):
    """Сервис отказал по существу (цензура, неверная модель) — повтор не поможет."""


@dataclass
class Started:
    provider: str
    op: str | None = None
    image: bytes | None = None
    by_photo: bool = False  # нарисовано по фото выбранных товаров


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
    base: bytes | None = None,
) -> Started:
    """``base`` — готовый общий вид этой комнаты: образец для другого ракурса (только OpenAI)."""
    s = get_settings()
    prompt = prompt_for(provider, stored)
    if provider == "openai":
        async with httpx.AsyncClient(timeout=180, transport=transport) as client:
            brief = parse_brief(stored) or {}
            refs = brief.get("refs") or [] if ai.photo_refs != "off" else []
            if refs or base:
                try:
                    got = await _openai_with_refs(client, ai, prompt, brief, refs, base)
                    if got is not None:
                        return Started(provider, image=got[0], by_photo=got[1])
                except (ImageError, httpx.HTTPError, KeyError, ValueError) as exc:
                    log.warning("Картинка по фото товаров не получилась, рисуем по тексту: %s", exc)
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


REF_MAX_BYTES = 8 * 1024 * 1024
REF_SIDE = 1024


async def _is_public(host: str) -> bool:
    """Адрес из фида магазина ведёт в интернет, а не во внутреннюю сеть сервера."""
    try:
        infos = await asyncio.get_running_loop().getaddrinfo(host, 443)
    except OSError:
        return False
    return bool(infos) and all(ipaddress.ip_address(i[4][0]).is_global for i in infos)


def _to_jpeg(raw: bytes) -> bytes:
    from PIL import Image

    with Image.open(io.BytesIO(raw)) as img:
        img = img.convert("RGB")
        img.thumbnail((REF_SIDE, REF_SIDE))
        out = io.BytesIO()
        img.save(out, "JPEG", quality=90)
        return out.getvalue()


async def _fetch_ref(client: httpx.AsyncClient, url: str) -> bytes | None:
    """Фото товара: только https, только публичный адрес, не больше 8 МБ, всегда картинка."""
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or not await _is_public(parts.hostname):
        return None
    try:
        async with client.stream("GET", url, timeout=20) as resp:
            if resp.status_code != 200:
                return None
            if not resp.headers.get("content-type", "image/").startswith("image/"):
                return None
            raw = b""
            async for chunk in resp.aiter_bytes():
                raw += chunk
                if len(raw) > REF_MAX_BYTES:
                    return None
        return _to_jpeg(raw)
    except Exception as exc:  # noqa: BLE001 — нет одного фото: рисуем с остальными
        log.info("Фото товара %s не скачалось: %s", url, exc)
        return None


async def _openai_with_refs(
    client: httpx.AsyncClient,
    ai: AiSettings,
    prompt: str,
    brief: dict[str, Any],
    refs: list[dict[str, str]],
    base: bytes | None = None,
) -> tuple[bytes, bool] | None:
    """Картинка по фото товаров (и по общему виду комнаты, если это другой ракурс) и признак
    «по фото товаров». None — ни одного образца нет, рисуем по тексту."""
    got = await asyncio.gather(*(_fetch_ref(client, str(r.get("url", ""))) for r in refs))
    pairs = [(str(r["slot"]), img) for r, img in zip(refs, got, strict=True) if img]
    if base is not None:
        try:
            base = _to_jpeg(base)
        except Exception:  # noqa: BLE001 — испорченный файл: рисуем без него
            base = None
    if not pairs and base is None:
        return None
    note = privacy.BASE_NOTE if base is not None else ""
    if pairs:
        note += privacy.refs_note(brief, [slot for slot, _ in pairs], 2 if base else 1)
    files = [img for _, img in pairs]
    if base is not None:
        files.insert(0, base)
    resp = await client.post(
        f"{openai_base(ai)}/images/edits",
        data={
            "model": ai.openai_model,
            "prompt": prompt + note,
            "size": "1536x1024",
            "quality": ai.openai_quality,
            "output_format": "jpeg",
            "n": "1",
        },
        files=[("image[]", (f"{i}.jpg", img, "image/jpeg")) for i, img in enumerate(files)],
        headers={"Authorization": f"Bearer {openai_key(ai)}"},
    )
    if resp.status_code >= 400:
        raise ImageError(_error_text(resp))
    item = resp.json()["data"][0]
    if item.get("b64_json"):
        return base64.b64decode(item["b64_json"]), bool(pairs)
    return await _download(client, str(item["url"])), bool(pairs)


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
