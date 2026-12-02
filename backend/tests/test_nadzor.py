"""Модель «Надзор + CRM»: тарифы по странам, оплата надзора и CRM, этапы без резерва."""

import json

from httpx import AsyncClient
from sqlalchemy import text

from app.modules.payments.bank import webhook_signature
from tests.conftest import idem, login
from tests.scenario import build_world, post


async def test_tariffs_and_quote(client: AsyncClient, admin: dict[str, str]) -> None:
    r = (await client.get("/api/v1/nadzor/tariffs")).json()
    codes = {c["code"]: c for c in r["countries"]}
    assert r["default_country"] == "RU"
    assert codes["RU"]["active"] and not codes["AE"]["active"]
    assert codes["AE"]["currency"] == "AED"
    q = (
        await client.get("/api/v1/nadzor/quote", params={"tariff": "standard", "area_m2": "60"})
    ).json()
    assert q["once_minor"] == 102_000_00 and q["visits"] == 8
    m = (
        await client.get(
            "/api/v1/nadzor/quote",
            params={"tariff": "standard", "area_m2": "60", "billing": "monthly"},
        )
    ).json()
    assert m["months"] == 4 and m["installment_minor"] == 26_775_00
    small = (
        await client.get("/api/v1/nadzor/quote", params={"tariff": "start", "area_m2": "20"})
    ).json()
    assert small["once_minor"] == 40_000_00  # минимальная цена
    closed = await client.get(
        "/api/v1/nadzor/quote", params={"tariff": "start", "area_m2": "60", "country": "AE"}
    )
    assert closed.status_code == 409

    # Админ включает ОАЭ и меняет цену — расчёт в дирхамах.
    cfg = (await client.get("/api/v1/admin/nadzor/config", headers=admin)).json()
    cfg["countries"]["AE"]["active"] = True
    cfg["countries"]["AE"]["tariffs"]["standard"]["price_m2"] = 90
    r = await client.put("/api/v1/admin/nadzor/config", json=cfg, headers={**admin, **idem()})
    assert r.status_code == 200, r.text
    ae = (
        await client.get(
            "/api/v1/nadzor/quote",
            params={"tariff": "standard", "area_m2": "90", "country": "AE"},
        )
    ).json()
    assert ae["currency"] == "AED" and ae["once_minor"] == 8100_00
    customer = await login(client, "+79160000077")
    r = await client.put("/api/v1/admin/nadzor/config", json=cfg, headers={**customer, **idem()})
    assert r.status_code == 403
    cfg["countries"] = {k: {**v, "active": False} for k, v in cfg["countries"].items()}
    r = await client.put("/api/v1/admin/nadzor/config", json=cfg, headers={**admin, **idem()})
    assert r.status_code == 422


async def test_nadzor_object_flow(client: AsyncClient, admin: dict[str, str], engine) -> None:  # type: ignore[no-untyped-def]
    w = await build_world(client, admin)
    oid = w.object_id
    # Объект создан как «Под ключ»: тариф надзора выбрать нельзя.
    body = {"tariff": "standard", "billing": "monthly", "accept_offer": True}
    r = await post(client, f"/api/v1/objects/{oid}/supervision", w.customer, body)
    assert r.json()["type"].endswith("not-nadzor")
    r = await client.put(
        f"/api/v1/objects/{oid}/work-model",
        json={"work_model": "nadzor"},
        headers={**w.customer, **idem()},
    )
    assert r.json()["work_model"] == "nadzor"
    obj = (await client.get(f"/api/v1/objects/{oid}", headers=w.customer)).json()
    assert obj["work_model"] == "nadzor"

    r = await post(
        client, f"/api/v1/objects/{oid}/supervision", w.customer, {**body, "accept_offer": False}
    )
    assert r.status_code == 422
    assert (
        await post(client, f"/api/v1/objects/{oid}/supervision", w.boss, body)
    ).status_code == 403
    state = (await post(client, f"/api/v1/objects/{oid}/supervision", w.customer, body)).json()
    plan = state["plan"]
    # 54,3 м² × 1 700 ₽ = 92 310 ₽; помесячно +5 % на 4 месяца.
    assert plan["total_minor"] == 4 * 24_231_38 and plan["status"] == "new"
    assert plan["visits_included"] == 8

    # Оплата первого взноса.
    pay = (await post(client, f"/api/v1/objects/{oid}/supervision/pay", w.customer)).json()
    assert pay["amount_minor"] == 24_231_38 and pay["pay_url"].endswith(pay["id"])
    again = (await post(client, f"/api/v1/objects/{oid}/supervision/pay", w.customer)).json()
    assert again["id"] == pay["id"]
    assert (
        await post(client, f"/api/v1/fake-bank/charges/{pay['id']}/pay", w.boss, {"success": True})
    ).status_code == 404
    # Вебхук банка с подписью проводит оплату; повтор безвреден.
    hook = json.dumps({"event_id": "c1", "payment_id": pay["id"], "status": "held"}).encode()
    for _ in range(2):
        ok = await client.post(
            "/api/v1/webhooks/bank",
            content=hook,
            headers={"X-Bank-Signature": webhook_signature(hook)},
        )
        assert ok.json() == {"ok": True}
    state = (await client.get(f"/api/v1/objects/{oid}/supervision", headers=w.customer)).json()
    assert state["plan"]["status"] == "active"
    assert state["plan"]["paid_minor"] == 24_231_38
    nxt = (await post(client, f"/api/v1/objects/{oid}/supervision/pay", w.customer)).json()
    assert nxt["period"] == 2 and nxt["id"] != pay["id"]

    # После оплаты модель и тариф не сменить.
    r = await client.put(
        f"/api/v1/objects/{oid}/work-model",
        json={"work_model": "turnkey"},
        headers={**w.customer, **idem()},
    )
    assert r.status_code == 409

    # Выезд эксперта — в счёт тарифа, бесплатно и сразу оплачен после назначения.
    so = (
        await post(client, f"/api/v1/objects/{oid}/service-orders", w.customer, {"type": "survey"})
    ).json()
    assert so["price_kop"] == 0
    r = await post(
        client,
        f"/api/v1/service-orders/{so['id']}/schedule",
        admin,
        {"inspector_id": w.user_ids["inspector"], "slot_at": "2026-12-10T10:00:00+03:00"},
    )
    assert r.json()["status"] == "paid", r.text

    # Этап: резерв закрыт, открывается без денег; после приёмки — сигнал «можно платить».
    sid = (
        await post(client, f"/api/v1/objects/{oid}/stages", w.estimator, {"title": "Стяжка"})
    ).json()["id"]
    async with engine.begin() as conn:
        await conn.execute(
            text("UPDATE objects SET status = 'contracting' WHERE id = :id"), {"id": oid}
        )
        await conn.execute(
            text("UPDATE stages SET work_budget_kop = 500000 WHERE id = :id"), {"id": sid}
        )
    r = await post(client, f"/api/v1/stages/{sid}/payments/hold", w.customer)
    assert r.json()["type"].endswith("direct-payments")
    assert (await post(client, f"/api/v1/stages/{sid}/open", w.stranger)).status_code == 404
    r = await post(client, f"/api/v1/stages/{sid}/open", w.boss)
    assert r.json().get("status") == "ready", r.text
    obj = (await client.get(f"/api/v1/objects/{oid}", headers=w.customer)).json()
    assert obj["status"] == "active"
    sig = (await client.get(f"/api/v1/objects/{oid}/supervision", headers=w.customer)).json()
    assert sig["signals"][0]["signal"] == "wait"
    r = await post(client, f"/api/v1/stages/{sid}/paid-direct", w.customer)
    assert r.json()["type"].endswith("stage-not-accepted")

    assert (await post(client, f"/api/v1/stages/{sid}/start", w.boss)).status_code == 200
    assert (await post(client, f"/api/v1/stages/{sid}/submit", w.boss)).status_code == 200
    act = (await post(client, f"/api/v1/stages/{sid}/acts", w.boss)).json()
    assert act["status"] == "sent", act
    for who in (w.boss, w.customer):
        req = (await post(client, f"/api/v1/acts/{act['id']}/sign/request", who)).json()
        r = await post(
            client,
            f"/api/v1/acts/{act['id']}/sign/confirm",
            who,
            {"signature_id": req["signature_id"], "code": req["debug_code"]},
        )
        assert r.status_code == 200, r.text
    sig = (await client.get(f"/api/v1/objects/{oid}/supervision", headers=w.customer)).json()
    assert sig["signals"][0]["signal"] == "pay"
    r = await post(client, f"/api/v1/stages/{sid}/paid-direct", w.customer)
    assert r.json()["status"] == "paid"
    async with engine.begin() as conn:
        n = await conn.scalar(
            text("SELECT count(*) FROM payments WHERE object_id = :id"), {"id": oid}
        )
    assert n == 0  # платформа не проводила денег за работы


async def test_crm_subscription(client: AsyncClient, admin: dict[str, str]) -> None:
    w = await build_world(client, admin, contractor=False)
    url = f"/api/v1/organizations/{w.org_id}/crm"
    assert (await client.get(url, headers=w.boss)).json()["subscription"] is None
    body = {"plan": "company", "accept_offer": True}
    assert (await post(client, url, w.foreman, body)).status_code == 403
    assert (await post(client, url, w.stranger, body)).status_code == 403
    sub = (await post(client, url, w.boss, body)).json()["subscription"]
    assert sub["status"] == "trial" and sub["price_minor"] == 7900_00 and sub["currency"] == "RUB"
    charge = (await post(client, f"{url}/pay", w.boss)).json()
    assert charge["amount_minor"] == 7900_00
    paid = (
        await post(
            client, f"/api/v1/fake-bank/charges/{charge['id']}/pay", w.boss, {"success": True}
        )
    ).json()
    assert paid["status"] == "paid"
    state = (await client.get(url, headers=w.boss)).json()["subscription"]
    assert state["status"] == "active" and state["paid_until"] > sub["paid_until"]
    ov = (await client.get("/api/v1/admin/nadzor/overview", headers=admin)).json()
    assert ov["revenue"] == {"RUB": 7900_00}
    assert ov["subscriptions"][0]["plan"] == "company"
