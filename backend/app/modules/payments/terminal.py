"""Терминал Т-Банка для оплаты услуг платформы, заданный в админке («Оплата»).

Модель «сервис без взаиморасчётов»: заказчик платит платформе за тариф, выезды приёмщика,
пакеты дизайна, строитель — за подписку CRM. Это обычный интернет-эквайринг: деньги сразу
на расчётный счёт, без безопасной сделки и выплат.

Владелец вводит в админке данные терминала из личного кабинета Т-Бизнеса: тестового
(ключ оканчивается на DEMO) и боевого. Переключатель «тест / боевой» выбирает, через какой
идут новые счета. Пароли в базе только зашифрованы (ключ шифрования выводится из JWT_SECRET)
и наружу из API не отдаются.

Выключено или ключей нет — счета идут через банк из настроек сервера (BANK_BACKEND):
на тестовом стенде это имитация с тестовой страницей оплаты.
"""

import base64
import hashlib
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from cryptography.fernet import Fernet, InvalidToken
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import SiteSetting

if TYPE_CHECKING:
    import httpx

    from app.modules.payments.bank import BankGateway, WebhookResult
    from app.modules.payments.tbank import TBankGateway

KEY = "tbank_pay"

# Подмена сетевого транспорта к банку — только для тестов.
_transport: "httpx.AsyncBaseTransport | None" = None


def set_transport(transport: "httpx.AsyncBaseTransport | None") -> None:
    global _transport
    _transport = transport


Mode = Literal["test", "live"]
# Системы налогообложения в чеке Т-Банка (54-ФЗ).
Taxation = Literal["osn", "usn_income", "usn_income_outcome", "esn", "patent"]
Vat = Literal["none", "vat0", "vat5", "vat7", "vat10", "vat20", "vat22"]

TERMINAL = Field(default="", max_length=60, pattern=r"^[A-Za-z0-9_.-]*$")


class TerminalSettings(BaseModel):
    """То, что видно и меняется в админке. Пароли сюда не входят."""

    on: bool = False
    mode: Mode = "test"
    test_terminal: str = TERMINAL
    live_terminal: str = TERMINAL
    # Чек 54-ФЗ через онлайн-кассу Т-Банка. Без кассы банк отклонит счёт с чеком,
    # поэтому чеки включаются отдельно, когда касса подключена в ЛК.
    receipts: bool = False
    taxation: Taxation = "usn_income"
    vat: Vat = "none"
    ffd: Literal["1.05", "1.2"] = "1.05"


@dataclass
class Terminal:
    """Терминал, через который идёт новый счёт."""

    mode: Mode
    key: str
    password: str


@dataclass
class Loaded:
    settings: TerminalSettings
    test_password: str | None
    live_password: str | None

    def active(self) -> Terminal | None:
        """Терминал для новых счетов: только если оплата включена и ключи введены."""
        s = self.settings
        if not s.on:
            return None
        key, password = (
            (s.test_terminal, self.test_password)
            if s.mode == "test"
            else (s.live_terminal, self.live_password)
        )
        return Terminal(s.mode, key, password) if key and password else None

    def passwords(self) -> dict[str, str]:
        """Все известные терминалы — для проверки подписи уведомлений. Уведомление по старому
        счёту проверяется, даже если режим уже переключили или оплату выключили."""
        s = self.settings
        out: dict[str, str] = {}
        if s.test_terminal and self.test_password:
            out[s.test_terminal] = self.test_password
        if s.live_terminal and self.live_password:
            out[s.live_terminal] = self.live_password
        return out


def _fernet() -> Fernet:
    raw = hashlib.sha256(("tbank-pay:" + get_settings().jwt_secret).encode()).digest()
    return Fernet(base64.urlsafe_b64encode(raw))


def _decrypt(value: object) -> str | None:
    if not value:
        return None
    try:
        return _fernet().decrypt(str(value).encode()).decode()
    except InvalidToken:
        return None  # сменили JWT_SECRET — пароль нужно ввести заново


async def load(db: AsyncSession) -> Loaded:
    row = await db.get(SiteSetting, KEY)
    raw = dict(row.value) if row is not None and isinstance(row.value, dict) else {}
    fields = {k: v for k, v in raw.items() if k in TerminalSettings.model_fields}
    try:
        settings = TerminalSettings(**fields)
    except ValueError:
        settings = TerminalSettings()
    return Loaded(
        settings, _decrypt(raw.get("test_password_enc")), _decrypt(raw.get("live_password_enc"))
    )


async def save(
    db: AsyncSession,
    settings: TerminalSettings,
    test_password: str | None = None,
    live_password: str | None = None,
    clear: tuple[Mode, ...] = (),
) -> None:
    row = await db.get(SiteSetting, KEY)
    old = dict(row.value) if row is not None and isinstance(row.value, dict) else {}
    value = {**old, **settings.model_dump()}
    for mode, password in (("test", test_password), ("live", live_password)):
        if mode in clear:
            value.pop(f"{mode}_password_enc", None)
        elif password:
            value[f"{mode}_password_enc"] = _fernet().encrypt(password.encode()).decode()
    if row is None:
        db.add(SiteSetting(key=KEY, value=value))
    else:
        row.value = value


async def charge_bank(db: AsyncSession) -> "BankGateway":
    """Банк для нового счёта за услугу платформы: терминал из админки, если оплата включена
    и ключи введены; иначе банк из настроек сервера."""
    from app.modules.payments.bank import get_bank
    from app.modules.payments.tbank import TBankGateway

    loaded = await load(db)
    terminal = loaded.active()
    if terminal is None:
        return get_bank()
    return TBankGateway(_transport, terminal=terminal, receipt=loaded.settings)


async def parse_webhook(db: AsyncSession, body: bytes) -> "WebhookResult | None":
    """Уведомление от терминала из админки. None — уведомление не от него."""
    from app.modules.payments.tbank import parse_notification

    terminals = {k: (p, "pay") for k, p in (await load(db)).passwords().items()}
    if not terminals:
        return None
    return parse_notification(body, terminals)


async def gateway_for_check(db: AsyncSession, terminal_key: str | None) -> "TBankGateway | None":
    """Шлюз для запроса статуса старого счёта — по терминалу, через который он выставлен."""
    from app.modules.payments.tbank import TBankGateway

    loaded = await load(db)
    s = loaded.settings
    for mode, key, password in (
        ("test", s.test_terminal, loaded.test_password),
        ("live", s.live_terminal, loaded.live_password),
    ):
        if key and password and key == terminal_key:
            return TBankGateway(_transport, terminal=Terminal(mode, key, password))  # type: ignore[arg-type]
    return None


def charge_meta(bank: "BankGateway") -> dict[str, str]:
    """Что запомнить у счёта: какой банк и терминал его выставили (для статуса и уведомлений)."""
    terminal = getattr(bank, "terminal", None)
    meta = {"gateway": bank.name}
    if terminal is not None:
        meta.update(terminal=terminal.key, mode=terminal.mode)
    return meta
