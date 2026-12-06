"""Отправка СМС: console — в журнал сервера (разработка, тестовый стенд), smsru — SMS.ru."""

import logging
from typing import Any, Protocol

import httpx

from app.core.config import get_settings
from app.core.problems import Problem

log = logging.getLogger("umny.sms")

SMSRU_URL = "https://sms.ru/sms/send"


class SmsSender(Protocol):
    async def send(self, phone: str, text: str) -> None: ...


class ConsoleSmsSender:
    """Для локальной разработки: сообщение пишется в лог backend."""

    async def send(self, phone: str, text: str) -> None:
        log.warning("СМС на %s: %s", phone, text)


class SmsRuSender:
    """SMS.ru (https://sms.ru/api/send). Телефон и текст в журнал не пишем — только итог."""

    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._transport = transport

    async def send(self, phone: str, text: str) -> None:
        s = get_settings()
        params: dict[str, Any] = {
            "api_id": s.smsru_api_id,
            "to": phone.lstrip("+"),
            "msg": text,
            "json": 1,
        }
        if s.sms_sender:
            params["from"] = s.sms_sender
        last: str = "нет ответа"
        # Одна повторная попытка при сетевой ошибке: код входа нужен человеку сейчас.
        for _ in range(2):
            try:
                async with httpx.AsyncClient(
                    timeout=s.sms_timeout_s, transport=self._transport
                ) as client:
                    resp = await client.post(SMSRU_URL, data=params)
                data = resp.json()
            except (httpx.HTTPError, ValueError) as exc:
                last = f"сеть: {exc.__class__.__name__}"
                continue
            one = next(iter((data.get("sms") or {}).values()), {})
            if data.get("status") == "OK" and one.get("status") == "OK":
                log.info("СМС отправлено, id %s", one.get("sms_id"))
                return
            code = one.get("status_code") or data.get("status_code")
            last = f"{code} {one.get('status_text') or data.get('status_text') or ''}"
            break
        log.error("SMS.ru не отправил СМС: %s", last)
        raise Problem(
            502,
            "sms-failed",
            "Не получилось отправить СМС",
            "Попробуйте ещё раз через минуту. Если не приходит — напишите в поддержку.",
        )


def get_sms_sender() -> SmsSender:
    provider = get_settings().sms_provider
    if provider == "console":
        return ConsoleSmsSender()
    if provider == "smsru":
        return SmsRuSender()
    raise RuntimeError(f"Неизвестный SMS-провайдер: {provider}")
