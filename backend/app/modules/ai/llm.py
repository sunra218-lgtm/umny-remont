"""Языковые модели: YandexGPT (Яндекс Облако) и GigaChat (Сбер) в РФ, а также любая текстовая
модель OpenAI-совместимого туннеля (SmartAPI и т. п.). Какая работает — выбирает администратор;
если выбранная не ответила, пробуем следующую, а потом отвечаем без нейросети.

В туннель (за границу) текст уходит только после повторной очистки от контактов и адресов.

Сообщения — список {"role": "user" | "assistant", "text": ...}; системный промпт отдельно.
"""

import logging
import time
import uuid
from dataclasses import dataclass

import httpx

from app.core.config import get_settings
from app.modules.ai.privacy import scrub
from app.modules.ai.settings import AiSettings, llm_chain, openai_base, openai_key

log = logging.getLogger(__name__)

YANDEX_URL = "https://llm.api.cloud.yandex.net/foundationModels/v1/completion"
GIGA_AUTH_URL = "https://ngw.devices.sberbank.ru:9443/api/v2/oauth"
GIGA_URL = "https://gigachat.devices.sberbank.ru/api/v1/chat/completions"


class LlmError(Exception):
    pass


@dataclass
class Reply:
    text: str
    by: str


_giga_token: dict[str, float | str] = {}


def _verify() -> str | bool:
    # У GigaChat сертификат Минцифры: путь к нему задаётся в GIGACHAT_CA_BUNDLE.
    return get_settings().gigachat_ca_bundle or True


async def _yandex(
    model: str,
    system: str,
    messages: list[dict[str, str]],
    temperature: float,
    max_tokens: int,
    transport: httpx.AsyncBaseTransport | None,
) -> str:
    s = get_settings()
    body = {
        "modelUri": f"gpt://{s.yandex_folder_id}/{model}",
        "completionOptions": {
            "stream": False,
            "temperature": temperature,
            "maxTokens": str(max_tokens),
        },
        "messages": [{"role": "system", "text": system}]
        + [{"role": m["role"], "text": m["text"]} for m in messages],
    }
    async with httpx.AsyncClient(timeout=30, transport=transport) as client:
        resp = await client.post(
            YANDEX_URL,
            json=body,
            headers={
                "Authorization": f"Api-Key {s.yandex_api_key}",
                "x-folder-id": s.yandex_folder_id or "",
            },
        )
        resp.raise_for_status()
        return str(resp.json()["result"]["alternatives"][0]["message"]["text"]).strip()


async def _giga_auth(client: httpx.AsyncClient) -> str:
    token = _giga_token.get("token")
    if isinstance(token, str) and float(_giga_token.get("exp", 0)) - 60 > time.time():
        return token
    s = get_settings()
    resp = await client.post(
        GIGA_AUTH_URL,
        data={"scope": s.gigachat_scope},
        headers={
            "Authorization": f"Basic {s.gigachat_auth_key}",
            "RqUID": str(uuid.uuid4()),
            "Accept": "application/json",
        },
    )
    resp.raise_for_status()
    data = resp.json()
    token = str(data["access_token"])
    # expires_at приходит в миллисекундах; токен живёт 30 минут.
    exp = float(data.get("expires_at", 0)) / 1000 or time.time() + 25 * 60
    _giga_token.update(token=token, exp=exp)
    return token


async def _gigachat(
    model: str,
    system: str,
    messages: list[dict[str, str]],
    temperature: float,
    max_tokens: int,
    transport: httpx.AsyncBaseTransport | None,
) -> str:
    async with httpx.AsyncClient(timeout=30, transport=transport, verify=_verify()) as client:
        token = await _giga_auth(client)
        resp = await client.post(
            GIGA_URL,
            json={
                "model": model,
                "temperature": temperature,
                "max_tokens": max_tokens,
                "messages": [{"role": "system", "content": system}]
                + [{"role": m["role"], "content": m["text"]} for m in messages],
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        if resp.status_code == 401:
            _giga_token.clear()
        resp.raise_for_status()
        return str(resp.json()["choices"][0]["message"]["content"]).strip()


async def _tunnel(
    ai: AiSettings,
    system: str,
    messages: list[dict[str, str]],
    temperature: float,
    max_tokens: int,
    transport: httpx.AsyncBaseTransport | None,
) -> str:
    body = {
        "model": ai.tunnel_chat_model,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "messages": [{"role": "system", "content": scrub(system)}]
        + [{"role": m["role"], "content": scrub(m["text"])} for m in messages],
    }
    async with httpx.AsyncClient(timeout=40, transport=transport) as client:
        resp = await client.post(
            f"{openai_base(ai)}/chat/completions",
            json=body,
            headers={"Authorization": f"Bearer {openai_key(ai)}"},
        )
        resp.raise_for_status()
        return str(resp.json()["choices"][0]["message"]["content"]).strip()


async def complete(
    ai: AiSettings,
    system: str,
    messages: list[dict[str, str]],
    *,
    temperature: float = 0.4,
    max_tokens: int = 700,
    transport: httpx.AsyncBaseTransport | None = None,
) -> Reply:
    """Ответ первой модели из цепочки, которая ответила. LlmError — не ответила ни одна."""
    for provider in llm_chain(ai):
        try:
            if provider == "yandexgpt":
                text = await _yandex(
                    ai.yandex_model, system, messages, temperature, max_tokens, transport
                )
            elif provider == "tunnel":
                text = await _tunnel(ai, system, messages, temperature, max_tokens, transport)
            else:
                text = await _gigachat(
                    ai.gigachat_model, system, messages, temperature, max_tokens, transport
                )
            if text:
                return Reply(text=text, by=provider)
        except (httpx.HTTPError, KeyError, IndexError, ValueError, TypeError) as exc:
            log.warning("%s не ответил: %s", provider, exc)
    raise LlmError("Языковая модель недоступна")
