"""Путь бригады к пилоту: подключение, «Первые шаги», «Что сделать бригаде», договор с подписью
подрядчика, СМС бригаде и инженеру на каждом шаге."""

from httpx import AsyncClient
from sqlalchemy import select

from app.models import Notification
from tests.conftest import idem, login
from tests.scenario import BOSS, World, build_world, post
from tests.test_estimates import _import, _to_estimating, _xlsx


async def _sms(engine, template: str) -> list[str]:  # type: ignore[no-untyped-def]
    async with engine.begin() as conn:
        rows = await conn.execute(
            select(Notification.user_id).where(Notification.template == template)
        )
        return [str(u) for u in rows.scalars()]


async def _step(client: AsyncClient, w: World, who: dict[str, str]) -> dict:  # type: ignore[type-arg]
    r = await client.get(f"/api/v1/objects/{w.object_id}/crew-step", headers=who)
    assert r.status_code == 200, r.text
    return r.json()


async def _sign_contract(client: AsyncClient, w: World, who: dict[str, str], name: str | None):  # type: ignore[no-untyped-def]
    url = f"/api/v1/objects/{w.object_id}/contract/sign"
    req = await post(client, f"{url}/request", who, {"full_name": name} if name else {})
    assert req.status_code == 200, req.text
    body = {"signature_id": req.json()["signature_id"], "code": req.json()["debug_code"]}
    return await post(client, f"{url}/confirm", who, body)


async def test_onboarding_and_team_sms(client: AsyncClient, admin: dict[str, str], engine) -> None:  # type: ignore[no-untyped-def]
    org = (
        await post(
            client,
            "/api/v1/organizations",
            admin,
            {"type": "contractor", "inn": "500100732259", "legal_name": "ИП Бригадиров"},
        )
    ).json()
    r = await post(
        client,
        f"/api/v1/organizations/{org['id']}/members",
        admin,
        {"phone": BOSS, "role": "contractor_admin", "full_name": "Иван"},
    )
    boss_id = r.json()["user_id"]
    assert await _sms(engine, "org_member_added") == [boss_id]
    boss = await login(client, BOSS)

    url = f"/api/v1/organizations/{org['id']}/onboarding"
    data = (await client.get(url, headers=boss)).json()
    assert {i["key"]: i["done"] for i in data["items"]} == {
        "verified": False,
        "profile": False,
        "portfolio": False,
        "prices": False,
        "team": False,
        "payouts": False,
    }
    assert data["open_tasks"] == 0

    # Руководитель сам добавляет прораба; прорабу СМС о подключении не нужно — ему придёт ссылка.
    r = await post(
        client,
        f"/api/v1/organizations/{org['id']}/members",
        boss,
        {"phone": "+79160000044", "role": "foreman"},
    )
    assert r.status_code == 201, r.text
    assert await _sms(engine, "org_member_added") == [boss_id]

    await post(client, f"/api/v1/organizations/{org['id']}/verify", admin)
    assert await _sms(engine, "org_verified") == [boss_id]
    r = await client.patch(
        f"/api/v1/organizations/{org['id']}",
        json={"bank_partner_id": "P-1"},
        headers={**admin, **idem()},
    )
    assert r.status_code == 200, r.text
    data = (await client.get(url, headers=boss)).json()
    done = {i["key"] for i in data["items"] if i["done"]}
    assert done == {"verified", "team", "payouts"}

    stranger = await login(client, "+79160000077")
    assert (await client.get(url, headers=stranger)).status_code == 403


async def test_crew_path_contract_and_sms(
    client: AsyncClient, admin: dict[str, str], engine
) -> None:  # type: ignore[no-untyped-def]
    w = await build_world(client, admin)
    boss_id = (await client.get("/api/v1/me", headers=w.boss)).json()["id"]
    step = await _step(client, w, w.boss)
    assert "замер" in step["text"].lower()
    # Заказчику подсказка бригады не нужна.
    assert (await _step(client, w, w.customer))["text"] is None

    await _to_estimating(client, w)
    assert w.user_ids["inspector"] in await _sms(engine, "service_scheduled")
    assert set(await _sms(engine, "survey_done")) == {boss_id, w.user_ids["estimator"]}
    step = await _step(client, w, w.boss)
    assert step["act_now"] and step["link"] == "estimates" and step["team_hint"]

    est = (
        await post(
            client,
            f"/api/v1/objects/{w.object_id}/estimates",
            w.boss,
            {"type": "full", "empty": True},
        )
    ).json()
    content = _xlsx([["Электрика", "Кухня", "работа", "Прокладка кабеля", "м.п.", 45, 320]])
    est = (await _import(client, w.estimator, est["id"], content)).json()["estimate"]
    step = await _step(client, w, w.boss)
    assert step["link"] == f"estimate:{est['id']}" and step["act_now"]
    await post(client, f"/api/v1/estimates/{est['id']}/submit", w.estimator)
    assert not (await _step(client, w, w.boss))["act_now"]
    req = (await post(client, f"/api/v1/estimates/{est['id']}/approve/request", w.customer)).json()
    r = await post(
        client,
        f"/api/v1/estimates/{est['id']}/approve",
        w.customer,
        {"signature_id": req["signature_id"], "code": req["debug_code"]},
    )
    assert r.status_code == 200, r.text
    assert boss_id in await _sms(engine, "estimate_approved")
    step = await _step(client, w, w.boss)
    assert step["link"] == "contract" and not step["act_now"]

    # Подрядчик не подписывает раньше заказчика.
    r = await post(client, f"/api/v1/objects/{w.object_id}/contract/sign/request", w.boss, {})
    assert r.status_code == 409 and r.json()["type"].endswith("customer-signs-first")

    stages = (await client.get(f"/api/v1/objects/{w.object_id}/stages", headers=w.customer)).json()
    hold = f"/api/v1/stages/{stages[0]['id']}/payments/hold"
    assert (
        await _sign_contract(client, w, w.customer, "Иванова Анна Сергеевна")
    ).status_code == 200
    assert await _sms(engine, "contract_to_sign") == [boss_id]

    # Пока подрядчик не подписал, резерв закрыт, а Мира говорит заказчику, чего ждём.
    r = await post(client, hold, w.customer)
    assert r.status_code == 409 and "подрядчик" in r.json()["title"]
    mira = (
        await client.get(f"/api/v1/objects/{w.object_id}/design/designer", headers=w.customer)
    ).json()
    assert "подрядчик" in mira["next_step"]
    seen = (await client.get(f"/api/v1/objects/{w.object_id}/contract", headers=w.boss)).json()
    assert seen["can_sign"] and not seen["needs_name"] and seen["contractor_signed_at"] is None
    step = await _step(client, w, w.boss)
    assert step["act_now"] and step["link"] == "contract"
    # Сметчик видит договор, но подписывает руководитель.
    est_view = await client.get(f"/api/v1/objects/{w.object_id}/contract", headers=w.estimator)
    assert est_view.json()["can_sign"] is False

    done = await _sign_contract(client, w, w.boss, None)
    assert done.status_code == 200, done.text
    assert done.json()["contractor_signed_at"] and not done.json()["can_sign"]
    assert await _sms(engine, "contract_signed") == [(await _me(client, w.customer))]
    r = await post(client, f"/api/v1/objects/{w.object_id}/contract/sign/request", w.boss, {})
    assert r.status_code == 409 and r.json()["type"].endswith("contract-signed")

    step = await _step(client, w, w.boss)
    assert "зарезервирует" in step["text"]
    r = await post(client, hold, w.customer)
    assert r.status_code == 201, r.text
    paid = await post(
        client, f"/api/v1/fake-bank/payments/{r.json()['id']}/pay", w.customer, {"success": True}
    )
    assert paid.json()["status"] == "held"
    step = await _step(client, w, w.boss)
    assert step["act_now"] and step["link"] == f"stage:{stages[0]['id']}"
    assert est["id"]


async def _me(client: AsyncClient, who: dict[str, str]) -> str:
    return (await client.get("/api/v1/me", headers=who)).json()["id"]


async def test_inspection_sms_to_admin_and_crew(
    client: AsyncClient, admin: dict[str, str], engine
) -> None:  # type: ignore[no-untyped-def]
    from tests.scenario import fund_stage

    w = await build_world(client, admin)
    sid = (
        await post(
            client,
            f"/api/v1/objects/{w.object_id}/stages",
            w.estimator,
            {"title": "Сантехника", "stage_type": "plumbing", "is_stop_point": True},
        )
    ).json()["id"]
    await fund_stage(client, engine, w, sid)
    await post(
        client,
        f"/api/v1/objects/{w.object_id}/assignments",
        w.boss,
        {"user_id": w.user_ids["foreman"], "role": "foreman"},
    )
    await post(client, f"/api/v1/stages/{sid}/start", w.boss)
    r = await post(client, f"/api/v1/stages/{sid}/submit", w.boss)
    assert r.json()["stage"]["status"] == "inspection"
    admin_id = await _me(client, admin)
    assert await _sms(engine, "inspection_needed") == [admin_id]

    insp = (
        await post(
            client,
            f"/api/v1/stages/{sid}/inspections",
            admin,
            {"inspector_id": w.user_ids["inspector"]},
        )
    ).json()
    r = await post(
        client,
        f"/api/v1/inspections/{insp['id']}/result",
        w.inspector,
        {"result": "remarks", "remarks": "Нет опрессовки"},
    )
    assert r.status_code == 200, r.text
    boss_id = await _me(client, w.boss)
    remarks = set(await _sms(engine, "inspection_remarks"))
    assert boss_id in remarks
    step = await _step(client, w, w.boss)
    assert step["act_now"] and "Сантехника" in step["text"]

    # Повторная сдача: выезда нет — снова сигнал администратору; после «Принято» — руководителю акт.
    await post(client, f"/api/v1/stages/{sid}/submit", w.boss)
    assert len(await _sms(engine, "inspection_needed")) == 2
    insp = (
        await post(
            client,
            f"/api/v1/stages/{sid}/inspections",
            admin,
            {"inspector_id": w.user_ids["inspector"]},
        )
    ).json()
    await post(
        client, f"/api/v1/inspections/{insp['id']}/result", w.inspector, {"result": "passed"}
    )
    assert await _sms(engine, "inspection_passed") == [boss_id]
    step = await _step(client, w, w.boss)
    assert "акт" in step["text"] and step["act_now"]

    # Инженер видит назначенные ему выезды с адресом.
    orders = (await client.get("/api/v1/service-orders", headers=w.inspector)).json()
    assert all(o["address"] for o in orders)
