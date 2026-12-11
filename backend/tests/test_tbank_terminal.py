"""Оплата услуг платформы через терминал Т-Банка из админки («Оплата»)."""

import json
from collections.abc import Iterator
from typing import Any

import httpx
import pytest
from httpx import AsyncClient

from app.modules.payments import terminal
from app.modules.payments.tbank import make_token, notification
from tests.conftest import idem
from tests.scenario import build_world, post

KEY, PASSWORD = "MoonraTestDEMO", "test-secret-1"
LIVE_KEY = "MoonraLive"
HOOK = "/api/v1/webhooks/bank"
ADMIN_URL = "/api/v1/admin/payments/tbank"


class Bank:
    """Т-Банк в тесте: проверяет подпись и отвечает как банк."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.state = "CONFIRMED"
        self.reject_token = False

    def handler(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        method = request.url.path.rsplit("/", 1)[-1]
        self.calls.append((method, body))
        if self.reject_token or body["Token"] != make_token(body, PASSWORD):
            return httpx.Response(
                200, json={"Success": False, "ErrorCode": "204", "Message": "Неверный токен"}
            )
        if method == "Init":
            pid = 500000 + len(self.calls)
            return httpx.Response(
                200,
                json={
                    "Success": True,
                    "Status": "NEW",
                    "PaymentId": pid,
                    "PaymentURL": f"https://pay.tbank.ru/{pid}",
                },
            )
        if method == "GetState":
            if body["PaymentId"] == "1":
                return httpx.Response(
                    200, json={"Success": False, "ErrorCode": "7", "Message": "Платёж не найден"}
                )
            return httpx.Response(200, json={"Success": True, "Status": self.state})
        if method == "Cancel":
            return httpx.Response(200, json={"Success": True, "Status": "REFUNDED"})
        return httpx.Response(200, json={"Success": True})


@pytest.fixture
def bank() -> Iterator[Bank]:
    fake = Bank()
    terminal.set_transport(httpx.MockTransport(fake.handler))
    yield fake
    terminal.set_transport(None)


async def _nadzor_object(client: AsyncClient, admin: dict[str, str]):  # type: ignore[no-untyped-def]
    w = await build_world(client, admin)
    r = await client.put(
        f"/api/v1/objects/{w.object_id}/work-model",
        json={"work_model": "nadzor"},
        headers={**w.customer, **idem()},
    )
    assert r.status_code == 200, r.text
    body = {"tariff": "standard", "billing": "monthly", "accept_offer": True}
    r = await post(client, f"/api/v1/objects/{w.object_id}/supervision", w.customer, body)
    assert r.status_code in (200, 201), r.text
    return w


async def test_terminal_settings_and_payment(
    client: AsyncClient, admin: dict[str, str], bank: Bank
) -> None:
    # По умолчанию оплата через Т-Банк выключена: счета идут через банк сервера (имитацию).
    out = (await client.get(ADMIN_URL, headers=admin)).json()
    assert out["active"] == "server" and out["settings"]["on"] is False
    assert out["webhook_url"].endswith("/api/v1/webhooks/bank")

    settings = {
        "on": True,
        "mode": "test",
        "test_terminal": KEY,
        "live_terminal": LIVE_KEY,
        "receipts": True,
        "taxation": "usn_income",
        "vat": "none",
        "ffd": "1.2",
    }
    r = await client.put(
        ADMIN_URL, json={**settings, "test_password": PASSWORD}, headers={**admin, **idem()}
    )
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["active"] == "tbank-test" and out["test_password_set"] is True
    assert out["live_password_set"] is False
    assert PASSWORD not in r.text

    # Повторное сохранение без пароля пароль не стирает.
    out = (await client.put(ADMIN_URL, json=settings, headers={**admin, **idem()})).json()
    assert out["test_password_set"] is True

    check = (await client.post(f"{ADMIN_URL}/check/test", headers={**admin, **idem()})).json()
    assert check["ok"] is True, check
    check = (await client.post(f"{ADMIN_URL}/check/live", headers={**admin, **idem()})).json()
    assert check["ok"] is False

    w = await _nadzor_object(client, admin)
    assert (await client.get(ADMIN_URL, headers=w.customer)).status_code == 403

    pay = (await post(client, f"/api/v1/objects/{w.object_id}/supervision/pay", w.customer)).json()
    assert pay["gateway"] == "tbank" and pay["test_mode"] is True
    assert pay["pay_url"].startswith("https://pay.tbank.ru/")
    method, init = bank.calls[-1]
    assert method == "Init" and init["TerminalKey"] == KEY
    assert init["Amount"] == pay["amount_minor"]
    assert init["NotificationURL"].endswith("/api/v1/webhooks/bank")
    receipt = init["Receipt"]
    assert receipt["Taxation"] == "usn_income" and receipt["FfdVersion"] == "1.2"
    item = receipt["Items"][0]
    assert item["Tax"] == "none" and item["MeasurementUnit"] == "шт"
    assert item["Amount"] == pay["amount_minor"] and receipt["Phone"]

    # Имитация оплаты для счёта Т-Банка закрыта.
    r = await post(
        client, f"/api/v1/fake-bank/charges/{pay['id']}/pay", w.customer, {"success": True}
    )
    assert r.status_code == 404

    # Уведомление с чужой подписью отклоняется.
    params = {
        "TerminalKey": KEY,
        "OrderId": pay["id"].replace("-", ""),
        "Success": True,
        "Status": "CONFIRMED",
        "PaymentId": 500001,
        "Amount": pay["amount_minor"],
    }
    bad = await client.post(HOOK, content=json.dumps(notification(params, "wrong")).encode())
    assert bad.status_code == 401
    for _ in range(2):  # повтор уведомления безвреден
        ok = await client.post(HOOK, content=json.dumps(notification(params, PASSWORD)).encode())
        assert ok.status_code == 200 and ok.text == "OK"
    state = (
        await client.get(f"/api/v1/objects/{w.object_id}/supervision", headers=w.customer)
    ).json()
    assert state["plan"]["paid_minor"] == pay["amount_minor"]
    assert state["plan"]["status"] == "active"

    # Уведомление не дошло: страница возврата спрашивает статус у банка сама.
    nxt = (await post(client, f"/api/v1/objects/{w.object_id}/supervision/pay", w.customer)).json()
    assert nxt["id"] != pay["id"] and nxt["status"] == "pending"
    bank.state = "NEW"
    still = (await post(client, f"/api/v1/charges/{nxt['id']}/check", w.customer)).json()
    assert still["status"] == "pending"
    bank.state = "CONFIRMED"
    done = (await post(client, f"/api/v1/charges/{nxt['id']}/check", w.customer)).json()
    assert done["status"] == "paid"
    assert bank.calls[-1][0] == "GetState"

    # Выключили — новые счета снова через банк сервера (на стенде — имитация).
    await client.put(ADMIN_URL, json={**settings, "on": False}, headers={**admin, **idem()})
    third = (
        await post(client, f"/api/v1/objects/{w.object_id}/supervision/pay", w.customer)
    ).json()
    assert third["gateway"] == "fake" and third["pay_url"].endswith(third["id"])


async def test_receipts_off_and_clear_password(
    client: AsyncClient, admin: dict[str, str], bank: Bank
) -> None:
    base = {"on": True, "mode": "test", "test_terminal": KEY, "receipts": False}
    await client.put(
        ADMIN_URL, json={**base, "test_password": PASSWORD}, headers={**admin, **idem()}
    )
    w = await _nadzor_object(client, admin)
    await post(client, f"/api/v1/objects/{w.object_id}/supervision/pay", w.customer)
    assert "Receipt" not in bank.calls[-1][1]

    out = (
        await client.put(
            ADMIN_URL, json={**base, "clear_test_password": True}, headers={**admin, **idem()}
        )
    ).json()
    assert out["test_password_set"] is False and out["active"] == "server"
    await client.put(ADMIN_URL, json={**base, "on": False}, headers={**admin, **idem()})


def test_bank_certificate_is_trusted() -> None:
    """Сайты Т-Банка подписаны корневым сертификатом Минцифры — он должен быть в доверенных."""
    import hashlib
    import ssl

    from app.modules.payments.tbank import RU_ROOT_CA, ssl_context

    der = ssl.PEM_cert_to_DER_cert(RU_ROOT_CA.read_text())
    assert hashlib.sha256(der).hexdigest().upper() == (
        "D26D2D0231B7C39F92CC738512BA54103519E4405D68B5BD703E9788CA8ECF31"
    )
    names = [
        dict(x[0] for x in c["subject"]).get("commonName") for c in ssl_context().get_ca_certs()
    ]
    assert "Russian Trusted Root CA" in names


async def test_admin_test_payment(client: AsyncClient, admin: dict[str, str], bank: Bank) -> None:
    """Проверочный платёж на 10 ₽: оплата, чек, возврат; в выручку не попадает."""
    base = {"on": True, "mode": "test", "test_terminal": KEY, "receipts": True, "ffd": "1.05"}
    await client.put(
        ADMIN_URL, json={**base, "test_password": PASSWORD}, headers={**admin, **idem()}
    )
    r = await client.post(
        "/api/v1/admin/payments/test", json={"amount_rub": 10}, headers={**admin, **idem()}
    )
    assert r.status_code == 201, r.text
    pay = r.json()
    assert pay["amount_minor"] == 1000 and pay["gateway"] == "tbank" and pay["test_mode"]
    init = bank.calls[-1][1]
    assert init["Amount"] == 1000 and init["Receipt"]["Items"][0]["Tax"] == "none"
    assert "FfdVersion" not in init["Receipt"]

    params = {
        "TerminalKey": KEY,
        "OrderId": pay["id"].replace("-", ""),
        "Success": True,
        "Status": "CONFIRMED",
        "PaymentId": int(pay["pay_url"].rsplit("/", 1)[-1]),
        "Amount": 1000,
    }
    ok = await client.post(HOOK, content=json.dumps(notification(params, PASSWORD)).encode())
    assert ok.text == "OK"
    listed = (await client.get("/api/v1/admin/payments/test", headers=admin)).json()
    assert listed[0]["status"] == "paid"

    r = await client.post(
        f"/api/v1/admin/payments/test/{pay['id']}/refund", headers={**admin, **idem()}
    )
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "refunded" and bank.calls[-1][0] == "Cancel"
    await client.put(ADMIN_URL, json={**base, "on": False}, headers={**admin, **idem()})
