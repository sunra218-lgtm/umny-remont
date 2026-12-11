"""Админка → «Оплата»: терминал Т-Банка для оплаты услуг платформы.

Пароли терминалов только принимаются: наружу отдаём лишь признак «пароль введён».
"""

import uuid
from datetime import datetime

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.core.audit import audit
from app.core.config import get_settings
from app.core.deps import DbSession, PlatformAdmin, client_ip
from app.core.problems import Problem
from app.core.security import utcnow
from app.models import PlatformCharge
from app.modules.payments import terminal as T

router = APIRouter(tags=["payments"])

PASSWORD = Field(default=None, max_length=100)


class TerminalOut(BaseModel):
    settings: T.TerminalSettings
    test_password_set: bool
    live_password_set: bool
    # Через что сейчас идут новые счета: tbank-test, tbank-live или server (банк из настроек
    # сервера; на тестовом стенде — имитация с тестовой страницей).
    active: str
    webhook_url: str
    success_url: str
    fail_url: str


class TerminalIn(T.TerminalSettings):
    test_password: str | None = PASSWORD
    live_password: str | None = PASSWORD
    clear_test_password: bool = False
    clear_live_password: bool = False


class CheckOut(BaseModel):
    ok: bool
    text: str


async def _out(db: DbSession) -> TerminalOut:
    loaded = await T.load(db)
    active = loaded.active()
    site = get_settings().public_base_url.rstrip("/")
    return TerminalOut(
        settings=loaded.settings,
        test_password_set=bool(loaded.test_password),
        live_password_set=bool(loaded.live_password),
        active=f"tbank-{active.mode}" if active else "server",
        webhook_url=f"{site}/api/v1/webhooks/bank",
        success_url=f"{site}/cabinet",
        fail_url=f"{site}/cabinet",
    )


@router.get("/admin/payments/tbank", response_model=TerminalOut, summary="Терминал Т-Банка")
async def get_terminal(current: PlatformAdmin, db: DbSession) -> TerminalOut:
    return await _out(db)


@router.put("/admin/payments/tbank", response_model=TerminalOut, summary="Сохранить терминал")
async def put_terminal(
    body: TerminalIn, current: PlatformAdmin, request: Request, db: DbSession
) -> TerminalOut:
    old = (await T.load(db)).settings
    settings = T.TerminalSettings(**body.model_dump(include=set(T.TerminalSettings.model_fields)))
    clear: tuple[T.Mode, ...] = tuple(
        m
        for m, flag in (("test", body.clear_test_password), ("live", body.clear_live_password))
        if flag
    )
    await T.save(
        db,
        settings,
        test_password=(body.test_password or "").strip() or None,
        live_password=(body.live_password or "").strip() or None,
        clear=clear,
    )
    audit(
        db,
        entity_type="site_setting",
        entity_id=None,
        action="tbank_terminal_changed",
        actor_id=current.id,
        ip=client_ip(request),
        old=old.model_dump(),
        new={
            **settings.model_dump(),
            "test_password_changed": bool(body.test_password) or body.clear_test_password,
            "live_password_changed": bool(body.live_password) or body.clear_live_password,
        },
    )
    await db.commit()
    return await _out(db)


@router.post(
    "/admin/payments/tbank/check/{mode}",
    response_model=CheckOut,
    summary="Проверить ключи терминала",
)
async def check_terminal(mode: T.Mode, current: PlatformAdmin, db: DbSession) -> CheckOut:
    """Счёт на 1 ₽ и сразу отмена: банк проверяет пару терминал/пароль. Деньги не списываются."""
    from app.modules.payments.tbank import TBankError, TBankGateway

    loaded = await T.load(db)
    key = loaded.settings.test_terminal if mode == "test" else loaded.settings.live_terminal
    password = loaded.test_password if mode == "test" else loaded.live_password
    if not key or not password:
        return CheckOut(ok=False, text="Сначала введите терминал и пароль и сохраните.")
    bank = TBankGateway(
        T._transport, terminal=T.Terminal(mode, key, password), receipt=loaded.settings
    )
    try:
        await bank.check_keys(current.user.phone)
    except TBankError as exc:
        if exc.code == "network":
            return CheckOut(ok=False, text="Банк не ответил. Попробуйте через минуту.")
        if exc.code in ("204", "501", "202"):
            return CheckOut(
                ok=False,
                text=f"Банк не принял ключи: {exc.message} (код {exc.code}). "
                "Проверьте терминал и пароль в личном кабинете.",
            )
        if exc.code == "309" and not loaded.settings.receipts:
            return CheckOut(
                ok=False,
                text="Ключи приняты, но в банке подключена онлайн-касса и счёт без чека он не "
                "принимает. Включите «Передавать чек в онлайн-кассу» ниже и сохраните.",
            )
        return CheckOut(ok=False, text=f"Банк ответил ошибкой: {exc.message} (код {exc.code}).")
    return CheckOut(ok=True, text="Ключи приняты, банк отвечает.")


# ---------- проверочный платёж ----------

TEST_KIND = "test"  # platform_charges.kind: платёж администратора для проверки кассы


class TestPayIn(BaseModel):
    amount_rub: int = Field(default=10, ge=1, le=1000)


class TestPayOut(BaseModel):
    id: uuid.UUID
    amount_minor: int
    status: str
    pay_url: str | None
    gateway: str
    test_mode: bool
    created_at: datetime
    paid_at: datetime | None


def _test_out(c: PlatformCharge) -> TestPayOut:
    meta = c.bank_payload or {}
    return TestPayOut(
        id=c.id,
        amount_minor=c.amount_minor,
        status=c.status,
        pay_url=c.pay_url if c.status == "pending" else None,
        gateway=str(meta.get("gateway") or "fake"),
        test_mode=meta.get("mode") == "test",
        created_at=c.created_at,
        paid_at=c.paid_at,
    )


@router.get("/admin/payments/test", response_model=list[TestPayOut], summary="Проверочные платежи")
async def list_test_payments(current: PlatformAdmin, db: DbSession) -> list[TestPayOut]:
    rows = (
        await db.execute(
            select(PlatformCharge)
            .where(PlatformCharge.kind == TEST_KIND)
            .order_by(PlatformCharge.created_at.desc())
            .limit(10)
        )
    ).scalars()
    return [_test_out(c) for c in rows]


@router.post(
    "/admin/payments/test",
    response_model=TestPayOut,
    status_code=201,
    summary="Создать проверочный платёж",
)
async def create_test_payment(
    body: TestPayIn, current: PlatformAdmin, request: Request, db: DbSession
) -> TestPayOut:
    """Счёт на небольшую сумму, чтобы проверить оплату и чек на настоящей карте. Деньги потом
    можно вернуть кнопкой «Вернуть». В выручку и партнёрские начисления не попадает."""
    from app.modules.nadzor.router import CHARGE_TTL
    from app.modules.payments.bank import ChargeItem

    amount = body.amount_rub * 100
    name = "Проверка оплаты на сайте moonra.pro"
    charge = PlatformCharge(
        kind=TEST_KIND,
        payer_id=current.id,
        amount_minor=amount,
        currency="RUB",
        purpose=name,
        period=1,
        status="pending",
    )
    db.add(charge)
    await db.flush()
    bank = await T.charge_bank(db)
    loaded = await T.load(db)
    result = await bank.create_charge(
        charge.id, amount, name, ChargeItem(name, amount, 0, current.user.phone)
    )
    charge.bank_op_id = result.bank_op_id
    charge.pay_url = result.pay_url
    charge.expires_at = min(result.expires_at, utcnow() + CHARGE_TTL)
    charge.bank_payload = T.charge_meta(bank)
    audit(
        db,
        entity_type="platform_charge",
        entity_id=charge.id,
        action="charge.created",
        actor_id=current.id,
        ip=client_ip(request),
        new={"kind": TEST_KIND, "amount_minor": amount, "receipts": loaded.settings.receipts},
    )
    await db.commit()
    return _test_out(charge)


@router.post(
    "/admin/payments/test/{charge_id}/refund",
    response_model=TestPayOut,
    summary="Вернуть проверочный платёж",
)
async def refund_test_payment(
    charge_id: uuid.UUID, current: PlatformAdmin, request: Request, db: DbSession
) -> TestPayOut:
    from app.modules.nadzor.router import apply_charge_event
    from app.modules.payments.bank import BankEvent
    from app.modules.payments.tbank import TBankError

    charge = await db.get(PlatformCharge, charge_id)
    if charge is None or charge.kind != TEST_KIND:
        raise Problem(404, "not-found", "Платёж не найден")
    if charge.status != "paid":
        raise Problem(409, "not-paid", "Вернуть можно только оплаченный платёж")
    meta = charge.bank_payload or {}
    if meta.get("gateway") == "tbank":
        bank = await T.gateway_for_check(db, meta.get("terminal"))
        if bank is None or not charge.bank_op_id:
            raise Problem(409, "no-terminal", "Терминал этого платежа больше не настроен")
        try:
            status = await bank.cancel(charge.bank_op_id, charge.amount_minor)
        except TBankError as exc:
            raise Problem(502, "bank-error", "Банк не провёл возврат", exc.message) from exc
        if status not in ("REFUNDED", "PARTIAL_REFUNDED", "REVERSED", "QUEUED", "CANCELED"):
            raise Problem(502, "bank-error", "Банк не провёл возврат", f"Статус банка: {status}")
    await apply_charge_event(db, BankEvent(f"test-refund-{charge.id}", charge.id, "refunded"))
    audit(
        db,
        entity_type="platform_charge",
        entity_id=charge.id,
        action="charge.refunded",
        actor_id=current.id,
        ip=client_ip(request),
        new={"kind": TEST_KIND, "amount_minor": charge.amount_minor},
    )
    await db.commit()
    return _test_out(charge)
