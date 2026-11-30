"""Договор подряда: появляется после утверждения полной сметы и назначения подрядчика,
подписывается кодом из СМС, без подписи деньги на этап не резервируются."""

from httpx import AsyncClient

from tests.scenario import World, build_world, post
from tests.test_estimates import _import, _to_estimating, _xlsx


async def _approved(client: AsyncClient, w: World) -> dict:  # type: ignore[type-arg]
    await _to_estimating(client, w)
    url = f"/api/v1/objects/{w.object_id}/estimates"
    est = (await post(client, url, w.boss, {"type": "full", "empty": True})).json()
    content = _xlsx(
        [
            ["Электрика", "Кухня", "работа", "Прокладка кабеля", "м.п.", 45, 320],
            ["Стяжка", "", "Работы", "Полусухая стяжка", "м²", "62,5", "850"],
        ]
    )
    est = (await _import(client, w.estimator, est["id"], content)).json()["estimate"]
    await post(client, f"/api/v1/estimates/{est['id']}/submit", w.estimator)
    req = (await post(client, f"/api/v1/estimates/{est['id']}/approve/request", w.customer)).json()
    r = await post(
        client,
        f"/api/v1/estimates/{est['id']}/approve",
        w.customer,
        {"signature_id": req["signature_id"], "code": req["debug_code"]},
    )
    assert r.status_code == 200, r.text
    return est


async def test_contract_before_estimate_is_not_ready(
    client: AsyncClient, admin: dict[str, str]
) -> None:
    w = await build_world(client, admin)
    r = await client.get(f"/api/v1/objects/{w.object_id}/contract", headers=w.customer)
    assert r.status_code == 200
    assert r.json()["ready"] is False and "полную смету" in r.json()["waiting_for"]
    r = await post(client, f"/api/v1/objects/{w.object_id}/contract/sign/request", w.customer, {})
    assert r.status_code == 409


async def test_contract_sign_unlocks_stage_reserve(
    client: AsyncClient, admin: dict[str, str]
) -> None:
    w = await build_world(client, admin)
    await _approved(client, w)
    stages = (await client.get(f"/api/v1/objects/{w.object_id}/stages", headers=w.customer)).json()
    hold_url = f"/api/v1/stages/{stages[0]['id']}/payments/hold"

    r = await post(client, hold_url, w.customer)
    assert r.status_code == 409 and r.json()["type"].endswith("contract-not-signed")

    c = (await client.get(f"/api/v1/objects/{w.object_id}/contract", headers=w.customer)).json()
    assert c["ready"] and c["can_sign"] and c["needs_name"] and c["signed_at"] is None
    assert c["contractor_name"] == "ООО «Ремонт»"
    assert c["total_kop"] == 45 * 32_000 + 6_250 * 850
    assert [s["title"] for s in c["stages"]] == ["Электрика", "Стяжка"]
    assert "Москва, ул. Новая, д. 1, кв. 10" in c["text"] and "ИНН 7707083893" in c["text"]

    # Подрядчик видит договор, но не подписывает за заказчика.
    seen = await client.get(f"/api/v1/objects/{w.object_id}/contract", headers=w.boss)
    assert seen.status_code == 200 and seen.json()["can_sign"] is False
    sign = f"/api/v1/objects/{w.object_id}/contract/sign"
    early = await post(client, f"{sign}/request", w.boss, {})
    assert early.status_code == 409 and early.json()["type"].endswith("customer-signs-first")
    assert (await post(client, f"{sign}/request", w.estimator, {})).status_code == 403

    # Мира и подсказка на странице объекта ведут к договору.
    mira = f"/api/v1/objects/{w.object_id}/design/designer"
    hint = (await client.get(mira, headers=w.customer)).json()
    assert hint["next_link"] == "contract" and "договор" in hint["next_step"]

    # Без ФИО договор не подписать.
    r = await post(client, f"{sign}/request", w.customer, {})
    assert r.status_code == 422
    req = (
        await post(client, f"{sign}/request", w.customer, {"full_name": "Иванова Анна Сергеевна"})
    ).json()
    bad = "000000" if req["debug_code"] != "000000" else "111111"
    wrong = await post(
        client, f"{sign}/confirm", w.customer, {"signature_id": req["signature_id"], "code": bad}
    )
    assert wrong.status_code == 400
    done = await post(
        client,
        f"{sign}/confirm",
        w.customer,
        {"signature_id": req["signature_id"], "code": req["debug_code"]},
    )
    assert done.status_code == 200, done.text
    body = done.json()
    assert body["signed_at"] and not body["can_sign"] and "Иванова Анна Сергеевна" in body["text"]
    assert (await post(client, f"{sign}/request", w.customer, {})).status_code == 409

    # Договор подписывают обе стороны: пока подрядчик не подписал, резерв закрыт.
    hint = (await client.get(mira, headers=w.customer)).json()
    assert hint["next_link"] == "contract" and "подрядчик" in hint["next_step"]
    assert (await post(client, hold_url, w.customer)).status_code == 409
    req = (await post(client, f"{sign}/request", w.boss, {})).json()
    crew = await post(
        client,
        f"{sign}/confirm",
        w.boss,
        {"signature_id": req["signature_id"], "code": req["debug_code"]},
    )
    assert crew.status_code == 200, crew.text
    assert crew.json()["contractor_signed_at"] and crew.json()["signed_at"]

    hint = (await client.get(mira, headers=w.customer)).json()
    assert hint["next_link"] == f"stage:{stages[0]['id']}" and "Электрика" in hint["next_step"]

    r = await post(client, hold_url, w.customer)
    assert r.status_code == 201, r.text

    # Новый подрядчик — новый договор: подпись прежнего к нему не относится.
    org = await post(
        client,
        "/api/v1/organizations",
        admin,
        {"type": "contractor", "inn": "7728168971", "legal_name": "ООО «Новые стены»"},
    )
    await post(client, f"/api/v1/organizations/{org.json()['id']}/verify", admin)
    r = await client.put(
        f"/api/v1/objects/{w.object_id}/contractor",
        json={"contractor_org_id": org.json()["id"]},
        headers={**admin, **{"Idempotency-Key": "change-contractor"}},
    )
    assert r.status_code == 200, r.text
    c = (await client.get(f"/api/v1/objects/{w.object_id}/contract", headers=w.customer)).json()
    assert c["signed_at"] is None and c["contractor_name"] == "ООО «Новые стены»"
