"""Голос Миры через Яндекс SpeechKit (Яндекс Облако, данные остаются в РФ).

Распознавание: короткая запись до 30 секунд, LPCM 16 кГц моно (её готовит браузер).
Озвучка: текст ответа → mp3. Ключ и каталог — те же, что у YandexGPT (YANDEX_API_KEY,
YANDEX_FOLDER_ID). Если ключа нет, голосом занимается сам браузер.
"""

import httpx

from app.core.config import get_settings

STT_URL = "https://stt.api.cloud.yandex.net/speech/v1/stt:recognize"
TTS_URL = "https://tts.api.cloud.yandex.net/speech/v1/tts:synthesize"
MAX_AUDIO = 1024 * 1024  # ограничение SpeechKit для коротких записей


class SpeechError(Exception):
    pass


def _headers() -> dict[str, str]:
    return {"Authorization": f"Api-Key {get_settings().yandex_api_key}"}


async def recognize(
    audio: bytes, sample_rate: int = 16000, transport: httpx.AsyncBaseTransport | None = None
) -> str:
    s = get_settings()
    params = {
        "lang": "ru-RU",
        "format": "lpcm",
        "sampleRateHertz": str(sample_rate),
        "folderId": s.yandex_folder_id or "",
    }
    try:
        async with httpx.AsyncClient(timeout=30, transport=transport) as client:
            resp = await client.post(STT_URL, params=params, content=audio, headers=_headers())
            resp.raise_for_status()
            return str(resp.json().get("result", "")).strip()
    except (httpx.HTTPError, ValueError) as exc:
        raise SpeechError(str(exc)) from exc


async def synthesize(
    text: str, voice: str, transport: httpx.AsyncBaseTransport | None = None
) -> bytes:
    s = get_settings()
    data = {
        "text": text[:4900],
        "lang": "ru-RU",
        "voice": voice,
        "format": "mp3",
        "folderId": s.yandex_folder_id or "",
    }
    try:
        async with httpx.AsyncClient(timeout=30, transport=transport) as client:
            resp = await client.post(TTS_URL, data=data, headers=_headers())
            resp.raise_for_status()
            return resp.content
    except httpx.HTTPError as exc:
        raise SpeechError(str(exc)) from exc
