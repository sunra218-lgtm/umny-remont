"""Партнёрская программа: ссылка, привязка клиента, начисления только с услуг платформы,
защита от накруток, подтверждение и выплата, акция для строителей."""

from httpx import AsyncClient
from sqlalchemy import text

from app.modules.payments.bank import BankEvent
from tests.conftest import idem, login
from tests.scenario import CUSTOMER, build_world, post

PARTNER = "+79160000077"
CLIENT = "+79160000078"


async def _login_ref(client: AsyncClient, phone: str, ref: str | None) -> dict[str, str]:
    from app.core.redis import get_redis

    await get_redis().delete(f"otp:cool:{phone}")
    sent = await client.post("/api/v1/auth/otp", json={"phone": phone})
    code = sent.json()["debug_code"]
    r = await client.post(
        "/api/v1/auth/otp/verify",
        json={
            "phone": phone,
            "code": code,
            "accept_pd_processing": True,
            "ref_code": ref,
            "utm": {"utm_source": "partner", "utm_content": ref or ""},
        },
    )
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def _move_partner_ip(engine, ip: str) -> None:  # type: ignore[no-untyped-def]
    """В тестах все входят с одного адреса; разводим партнёра и клиента по разным IP."""
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE device_sessions SET ip = CAST(:ip AS inet)"), {"ip": ip})
        await conn.execute(
            text("UPDATE partners SET offer_accepted_ip = CAST(:ip AS inet)"), {"ip": ip}
        )


async def _join(client: AsyncClient, who: dict[str, str], kind: str = "realtor") -> dict:  # type: ignore[type-arg]
    r = await post(client, "/api/v1/partner/join", who, {"kind": kind, "accept_offer": False})
    assert r.status_code == 422
    r = await post(client, "/api/v1/partner/join", who, {"kind": kind, "accept_offer": True})
    assert r.status_code == 200, r.text
    return r.json()


async def _control_paid(client: AsyncClient, who: dict[str, str]) -> dict:  # type: ignore[type-arg]
    obj = (
        await post(
            client,
            "/api/v1/objects",
            who,
            {"address_text": "Москва, ул. Тестовая, д. 5, кв. 1", "area_m2": "50"},
        )
    ).json()
    oid = obj["id"]
    r = await client.put(
        f"/api/v1/objects/{oid}/work-model",
        json={"work_model": "nadzor"},
        headers={**who, **idem()},
    )
    assert r.status_code == 200, r.text
    body = {"tariff": "control", "billing": "once", "accept_offer": True}
    assert (await post(client, f"/api/v1/objects/{oid}/supervision", who, body)).status_code == 200
    charge = (await post(client, f"/api/v1/objects/{oid}/supervision/pay", who)).json()
    paid = await post(
        client, f"/api/v1/fake-bank/charges/{charge['id']}/pay", who, {"success": True}
    )
    assert paid.json()["status"] == "paid", paid.text
    return charge


async def test_referral_accrual_approve_payout(  # type: ignore[no-untyped-def]
    client: AsyncClient, admin: dict[str, str], engine
) -> None:
    program = (await client.get("/api/v1/partners/program")).json()
    assert program["rate_pct"] == "10" and program["months"] == 12
    assert program["realtor_free_objects"] == 3 and program["builder_first_free_limit"] == 100

    partner = await login(client, PARTNER)
    me = await _join(client, partner)
    code = me["partner"]["code"]
    assert len(code) == 7
    assert (await client.get(f"/api/v1/partners/check/{code.lower()}")).json()["valid"]
    assert not (await client.get("/api/v1/partners/check/NOPE123")).json()["valid"]

    # Клиент пришёл по ссылке и сразу зарегистрировался.
    await _move_partner_ip(engine, "10.9.9.9")
    buyer = await _login_ref(client, CLIENT, code)
    me = (await client.get("/api/v1/partner/me", headers=buyer)).json()
    assert me["referred"] and not me["can_enter_code"]

    charge = await _control_paid(client, buyer)
    pme = (await client.get("/api/v1/partner/me", headers=partner)).json()
    assert pme["partner"]["clients"] == 1
    [rw] = pme["rewards"]
    assert rw["amount_minor"] == charge["amount_minor"] // 10
    assert rw["status"] == "pending"
    # Партнёр не видит адрес объекта и полный телефон клиента.
    assert "Тестовая" not in rw["purpose"]
    assert CLIENT not in pme["referrals"][0]["client"]
    assert pme["referrals"][0]["client"].endswith("78")

    # До конца срока на возврат подтвердить нельзя.
    r = await post(client, "/api/v1/admin/partners-rewards/approve", admin, {"ids": [rw["id"]]})
    assert r.json() == {"approved": 0, "skipped": 1}
    async with engine.begin() as conn:
        await conn.execute(
            text("UPDATE partner_rewards SET available_at = now() - interval '1 day'")
        )
    r = await post(client, "/api/v1/admin/partners-rewards/approve", admin, {"ids": [rw["id"]]})
    assert r.json()["approved"] == 1

    pid = pme["partner"]["id"]
    # Без реквизитов и согласия выплату не отметить.
    r = await post(client, f"/api/v1/admin/partners/{pid}/payouts", admin, {"currency": "RUB"})
    assert r.json()["type"].endswith("no-payout-details")
    details = {
        "payee_type": "self_employed",
        "payee_name": "Петров Пётр Петрович",
        "payee_inn": "500100732259",
        "bank_bik": "044525225",
        "bank_account": "40817810938160925982",
        "accept_pd": False,
    }
    r = await client.put(
        "/api/v1/partner/payout-details", json=details, headers={**partner, **idem()}
    )
    assert r.status_code == 422
    r = await client.put(
        "/api/v1/partner/payout-details",
        json={**details, "accept_pd": True},
        headers={**partner, **idem()},
    )
    assert r.status_code == 200, r.text
    r = await post(
        client,
        f"/api/v1/admin/partners/{pid}/payouts",
        admin,
        {"currency": "RUB", "reference": "п/п 15", "receipt": "чек 2001abc"},
    )
    assert r.status_code == 201, r.text
    assert r.json()["payouts"][0]["amount_minor"] == rw["amount_minor"]
    pme = (await client.get("/api/v1/partner/me", headers=partner)).json()
    assert pme["partner"]["totals"][0]["paid_minor"] == rw["amount_minor"]

    # Возврат клиенту после выплаты — удержание из следующей выплаты.
    import uuid

    from sqlalchemy.ext.asyncio import AsyncSession

    from app.modules.nadzor.router import apply_charge_event

    async with AsyncSession(engine, expire_on_commit=False) as db:
        await apply_charge_event(
            db,
            BankEvent(event_id="refund-1", payment_id=uuid.UUID(charge["id"]), status="refunded"),
        )
        await db.commit()
    pme = (await client.get("/api/v1/partner/me", headers=partner)).json()
    totals = pme["partner"]["totals"][0]
    assert totals["approved_minor"] == -rw["amount_minor"]


async def test_antifraud(client: AsyncClient, admin: dict[str, str], engine) -> None:  # type: ignore[no-untyped-def]
    partner = await login(client, PARTNER)
    code = (await _join(client, partner))["partner"]["code"]
    await _move_partner_ip(engine, "10.9.9.9")

    # Себя не пригласить.
    r = await post(client, "/api/v1/partner/bind", partner, {"code": code})
    assert r.json()["type"].endswith("ref-self")

    # Клиент ввёл код сам в кабинете — можно один раз.
    buyer = await login(client, CLIENT)
    assert (await client.get("/api/v1/partner/me", headers=buyer)).json()["can_enter_code"]
    r = await post(client, "/api/v1/partner/bind", buyer, {"code": "zzzz-zzz"})
    assert r.json()["type"].endswith("ref-not-found")
    r = await post(client, "/api/v1/partner/bind", buyer, {"code": code})
    assert r.status_code == 200, r.text
    assert r.json()["referred"]
    r = await post(client, "/api/v1/partner/bind", buyer, {"code": code})
    assert r.json()["type"].endswith("ref-already")

    # Взаимное приглашение отклоняется.
    code2 = (await _join(client, buyer))["partner"]["code"]
    r = await post(client, "/api/v1/partner/bind", partner, {"code": code2})
    assert r.json()["type"].endswith("ref-mutual")

    # Старый клиент (зарегистрирован давно) ссылкой не перепривязывается.
    old = await login(client, CUSTOMER)
    async with engine.begin() as conn:
        await conn.execute(
            text("UPDATE users SET created_at = now() - interval '60 days' WHERE phone = :p"),
            {"p": CUSTOMER},
        )
    r = await post(client, "/api/v1/partner/bind", old, {"code": code2})
    assert r.json()["type"].endswith("ref-too-late")

    # Тот же IP, что у партнёра, — привязка на проверке, начисление не подтвердить.
    third = "+79160000079"
    await _move_partner_ip(engine, "127.0.0.1")
    from app.core.redis import get_redis

    await get_redis().delete(f"otp:cool:{third}")
    sent = await client.post("/api/v1/auth/otp", json={"phone": third})
    await client.post(
        "/api/v1/auth/otp/verify",
        json={
            "phone": third,
            "code": sent.json()["debug_code"],
            "accept_pd_processing": True,
            "ref_code": code,
        },
    )
    flagged = (await client.get("/api/v1/admin/partners-flagged", headers=admin)).json()
    assert len(flagged) == 1
    r = await post(
        client,
        f"/api/v1/admin/partners-referrals/{flagged[0]['id']}/review",
        admin,
        {"decision": "reject", "reason": "Свой второй номер"},
    )
    assert r.json()["status"] == "rejected"

    # Администратор может привязать клиента вручную и поменять ставку партнёру.
    pid = (await client.get("/api/v1/partner/me", headers=partner)).json()["partner"]["id"]
    r = await client.patch(
        f"/api/v1/admin/partners/{pid}",
        json={"rate_pct": "15", "months": 24},
        headers={**admin, **idem()},
    )
    assert float(r.json()["partner"]["rate_pct"]) == 15
    assert r.json()["partner"]["custom_terms"]


async def test_builder_first_object_free(client: AsyncClient, admin: dict[str, str]) -> None:
    w = await build_world(client, admin)
    oid = w.object_id
    r = await client.put(
        f"/api/v1/objects/{oid}/work-model",
        json={"work_model": "nadzor"},
        headers={**w.customer, **idem()},
    )
    assert r.status_code == 200
    own = {"tariff": "builder", "accept_offer": True}
    plan = (await post(client, f"/api/v1/objects/{oid}/supervision", w.boss, own)).json()["plan"]
    assert plan["promo"] == "builder_first"
    assert plan["total_minor"] == 0 and plan["status"] == "paid"

    # Второй объект той же бригады — уже платно.
    obj2 = (
        await post(
            client,
            "/api/v1/objects",
            w.customer,
            {"address_text": "Москва, ул. Вторая, д. 2", "area_m2": "40"},
        )
    ).json()["id"]
    await client.put(
        f"/api/v1/objects/{obj2}/contractor",
        json={"contractor_org_id": w.org_id},
        headers={**admin, **idem()},
    )
    await client.put(
        f"/api/v1/objects/{obj2}/work-model",
        json={"work_model": "nadzor"},
        headers={**w.customer, **idem()},
    )
    plan2 = (await post(client, f"/api/v1/objects/{obj2}/supervision", w.boss, own)).json()["plan"]
    assert plan2["promo"] is None and plan2["total_minor"] > 0

    # Акцию можно выключить в админке.
    cfg = (await client.get("/api/v1/admin/partners/config", headers=admin)).json()
    r = await client.put(
        "/api/v1/admin/partners/config",
        json={**cfg, "builder_first_free": False},
        headers={**admin, **idem()},
    )
    assert r.status_code == 200
    assert not (await client.get("/api/v1/partners/program")).json()["builder_first_free"]
