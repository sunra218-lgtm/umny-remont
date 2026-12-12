"""Почтовый ящик бренда (Яндекс 360): отправка по SMTP и чтение входящих по IMAP.

Стандартные smtplib/imaplib в отдельном потоке. В тестах подменяется через set_mailer().
"""

import asyncio
import email
import imaplib
import smtplib
import ssl
from dataclasses import dataclass
from datetime import date
from email.message import EmailMessage, Message
from typing import Protocol

SMTP_HOST, SMTP_PORT = "smtp.yandex.ru", 465
IMAP_HOST, IMAP_PORT = "imap.yandex.ru", 993
TIMEOUT = 30


class MailError(Exception):
    """Понятная админу ошибка почты. recipient — виноват адрес получателя, а не ящик."""

    def __init__(self, text: str, recipient: bool = False) -> None:
        super().__init__(text)
        self.recipient = recipient


@dataclass
class Account:
    login: str
    password: str


class Mailer(Protocol):
    async def send(self, account: Account, msg: EmailMessage) -> None: ...

    async def inbox_since(self, account: Account, since: date) -> list[Message]: ...

    async def check(self, account: Account) -> None: ...


def _explain(err: Exception) -> MailError:
    text = str(err)
    if (
        isinstance(err, smtplib.SMTPAuthenticationError)
        or "AUTHENTICATIONFAILED" in text
        or (isinstance(err, imaplib.IMAP4.error) and "auth" in text.lower())
    ):
        return MailError(
            "Почта не пустила: неверный адрес или пароль приложения. Создайте новый пароль "
            "приложения в Яндекс ID (тип «Почта») и вставьте его заново."
        )
    if isinstance(err, smtplib.SMTPRecipientsRefused):
        return MailError(
            "Почта отказалась принять адрес получателя — проверьте адрес магазина.", recipient=True
        )
    if isinstance(err, TimeoutError | OSError):
        return MailError(f"Не удалось связаться с почтой Яндекса: {text or type(err).__name__}")
    return MailError(f"Ошибка почты: {text or type(err).__name__}")


class YandexMailer:
    def _send(self, account: Account, msg: EmailMessage) -> None:
        ctx = ssl.create_default_context()
        with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=TIMEOUT, context=ctx) as s:
            s.login(account.login, account.password)
            s.send_message(msg)

    def _imap(self, account: Account) -> imaplib.IMAP4_SSL:
        ctx = ssl.create_default_context()
        box = imaplib.IMAP4_SSL(IMAP_HOST, IMAP_PORT, ssl_context=ctx, timeout=TIMEOUT)
        box.login(account.login, account.password)
        return box

    def _inbox_since(self, account: Account, since: date) -> list[Message]:
        box = self._imap(account)
        try:
            box.select("INBOX", readonly=True)  # только читаем: письма остаются непрочитанными
            _, data = box.search(None, "SINCE", since.strftime("%d-%b-%Y"))
            ids = (data[0] or b"").split()[-300:]
            out: list[Message] = []
            for num in ids:
                _, parts = box.fetch(num, "(BODY.PEEK[]<0.60000>)")
                for part in parts:
                    if isinstance(part, tuple):
                        out.append(email.message_from_bytes(part[1]))
            return out
        finally:
            try:
                box.logout()
            except Exception:  # noqa: S110
                pass

    def _check(self, account: Account) -> None:
        ctx = ssl.create_default_context()
        with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=TIMEOUT, context=ctx) as s:
            s.login(account.login, account.password)
        self._imap(account).logout()

    async def send(self, account: Account, msg: EmailMessage) -> None:
        try:
            await asyncio.to_thread(self._send, account, msg)
        except Exception as err:
            raise _explain(err) from err

    async def inbox_since(self, account: Account, since: date) -> list[Message]:
        try:
            return await asyncio.to_thread(self._inbox_since, account, since)
        except Exception as err:
            raise _explain(err) from err

    async def check(self, account: Account) -> None:
        try:
            await asyncio.to_thread(self._check, account)
        except Exception as err:
            raise _explain(err) from err


_mailer: Mailer | None = None


def set_mailer(mailer: Mailer | None) -> None:
    """Только для тестов."""
    global _mailer
    _mailer = mailer


def get_mailer() -> Mailer:
    return _mailer or YandexMailer()
