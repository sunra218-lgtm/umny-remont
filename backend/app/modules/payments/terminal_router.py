"""Админка → «Оплата»: терминал Т-Банка для оплаты услуг платформы.

Пароли терминалов только принимаются: наружу отдаём лишь признак «пароль введён».
"""

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from app.core.audit import audit
from app.core.config import get_settings
from app.core.deps import DbSession, PlatformAdmin, client_ip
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
