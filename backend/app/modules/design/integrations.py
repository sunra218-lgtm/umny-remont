"""Внешние сервисы умного дизайна. Каждый включается настройкой и по умолчанию выключен.

* Чтение плана БТИ: ``DESIGN_PLAN_READER=yandex_ocr`` — Yandex Vision OCR читает экспликацию
  помещений; по умолчанию (``manual``) комнаты заготавливаются по площади квартиры.
* Картинки комнат — в app/modules/ai/images.py (OpenAI, Flux или YandexART, выбор в админке);
  без них сайт рисует схему комнаты в цветах отделки.
* Ролики: внешний «контент-завод» — app/modules/factory (адрес и ключ в админке
  или CONTENT_FACTORY_URL/KEY). Пока завод не подключён, кнопки ролика нет.
  Формат обмена — docs/content-factory.md.

Наружу уходят только план (для OCR) и описание отделки — без имён, телефонов и адреса.
"""

import base64
import logging

import httpx

from app.core.config import get_settings

log = logging.getLogger(__name__)

OCR_URL = "https://ocr.api.cloud.yandex.net/ocr/v1/recognizeText"


class IntegrationError(Exception):
    pass


def _yandex_headers() -> dict[str, str]:
    s = get_settings()
    return {"Authorization": f"Api-Key {s.yandex_api_key}", "x-folder-id": s.yandex_folder_id or ""}


def plan_reader_enabled() -> bool:
    s = get_settings()
    return s.design_plan_reader == "yandex_ocr" and bool(s.yandex_api_key and s.yandex_folder_id)


async def read_plan(
    data: bytes, content_type: str, transport: httpx.AsyncBaseTransport | None = None
) -> str:
    """Текст с плана БТИ через Yandex Vision OCR."""
    mime = {"image/jpeg": "JPEG", "image/png": "PNG", "application/pdf": "PDF"}.get(
        content_type, "JPEG"
    )
    body = {
        "mimeType": mime,
        "languageCodes": ["ru"],
        "model": "page",
        "content": base64.b64encode(data).decode(),
    }
    async with httpx.AsyncClient(timeout=30, transport=transport) as client:
        resp = await client.post(OCR_URL, json=body, headers=_yandex_headers())
        resp.raise_for_status()
        return str(resp.json()["result"]["textAnnotation"]["fullText"])
