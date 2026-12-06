"""Сервис без взаиморасчётов: тарифы «Контроль» / «Проект + Контроль» / «Свой объект»,
приёмщик по желанию, договор с прямыми расчётами и акт для обеих сторон."""

from httpx import AsyncClient
from sqlalchemy import text

from app.modules.contracts import template
from app.modules.nadzor import tariffs as T
from tests.conftest import idem
from tests.scenario import build_world, post


async def _nadzor(client: AsyncClient, w) -> str:  # type: ignore[no-untyped-def]
    r = await client.put(
        f"/api/v1/objects/{w.object_id}/work-model",
        json={"work_model": "nadzor"},
        headers={**w.customer, **idem()},
    )
    assert r.status_code == 200, r.text
    return str(w.object_id)


async def _pay(client: AsyncClient, who: dict[str, str], url: str) -> dict:  # type: ignore[type-arg]
    charge = (await post(client, url, who)).json()
    paid = await post(
        client, f"/api/v1/fake-bank/charges/{charge['id']}/pay", who, {"success": True}
    )
    assert paid.json()["status"] == "paid", paid.text
    return charge


async def test_service_quotes(client: AsyncClient) -> None:
    async def q(**params: str) -> dict:  # type: ignore[type-arg]
        return (await client.get("/api/v1/nadzor/quote", params=params)).json()

    c = await q(tariff="control", area_m2="60")
    assert c["once_minor"] == 14_900_00 and c["visits"] == 0
    m = await q(tariff="control", area_m2="60", billing="monthly")
    assert m["installment_minor"] == 4_900_00 and m["months"] == 4
    assert (await q(tariff="project", area_m2="55"))["once_minor"] == 39_900_00
    # Сверх 60 м² — 490 ₽ за каждый метр.
    assert (await q(tariff="project", area_m2="72"))["once_minor"] == 45_780_00
    tariffs = (await client.get("/api/v1/nadzor/tariffs")).json()
    ru = next(c for c in tariffs["countries"] if c["code"] == "RU")
    assert [t["code"] for t in ru["tariffs"]][:2] == ["control", "project"]
    assert ru["inspector"]["pack3"] == "22900"


def test_old_saved_config_gets_new_tariffs() -> None:
    old = {
        "countries": {
            "RU": {
                **{
                    k: v for k, v in T.DEFAULT_CONFIG["countries"]["RU"].items() if k != "inspector"
                },
                "tariffs": {
                    k: v
                    for k, v in T.DEFAULT_CONFIG["countries"]["RU"]["tariffs"].items()
                    if k in T.REQUIRED_TARIFFS
                },
            }
        }
    }
    cfg = T.NadzorConfig.model_validate(old)
    assert "control" in cfg.countries["RU"].tariffs and cfg.countries["RU"].inspector


async def test_control_flow_without_inspector(  # type: ignore[no-untyped-def]
    client: AsyncClient, admin: dict[str, str], engine
) -> None:
    w = await build_world(client, admin)
    oid = await _nadzor(client, w)
    # «Свой объект» выбирает только руководитель подрядчика.
    own = {"tariff": "builder", "accept_offer": True}
    assert (
        await post(client, f"/api/v1/objects/{oid}/supervision", w.customer, own)
    ).status_code == 403
    body = {"tariff": "control", "billing": "monthly", "accept_offer": True}
    plan = (await post(client, f"/api/v1/objects/{oid}/supervision", w.customer, body)).json()[
        "plan"
    ]
    assert plan["total_minor"] == 4 * 4_900_00 and plan["visits_included"] == 0
    # Приёмщика до оплаты тарифа не купить.
    r = await post(client, f"/api/v1/objects/{oid}/supervision/visits", w.customer, {"pack": "one"})
    assert r.json()["type"].endswith("supervision-not-paid")
    await _pay(client, w.customer, f"/api/v1/objects/{oid}/supervision/pay")

    # Стоп-точка не ждёт инспектора: этап сразу уходит на приёмку заказчику.
    sid = (
        await post(
            client,
            f"/api/v1/objects/{oid}/stages",
            w.estimator,
            {"title": "Электрика", "is_stop_point": True},
        )
    ).json()["id"]
    async with engine.begin() as conn:
        await conn.execute(
            text("UPDATE objects SET status = 'contracting' WHERE id = :id"), {"id": oid}
        )
        await conn.execute(
            text("UPDATE stages SET work_budget_kop = 500000 WHERE id = :id"), {"id": sid}
        )
    assert (await post(client, f"/api/v1/stages/{sid}/open", w.boss)).status_code == 200
    assert (await post(client, f"/api/v1/stages/{sid}/start", w.boss)).status_code == 200
    sub = (await post(client, f"/api/v1/stages/{sid}/submit", w.boss)).json()
    assert sub["stage"]["status"] == "acceptance", sub
    act = (await post(client, f"/api/v1/stages/{sid}/acts", w.boss)).json()
    assert act["status"] == "sent", act

    # Акт одним текстом для обеих сторон.
    for who in (w.boss, w.customer):
        doc = (await client.get(f"/api/v1/acts/{act['id']}/document", headers=who)).json()
        assert "напрямую Заказчиком Подрядчику" in doc["text"]
        assert "5 000,00 ₽" in doc["text"]
    r = await client.get(f"/api/v1/acts/{act['id']}/document", headers=w.stranger)
    assert r.status_code == 404

    # Пакет «3 приёмки»: после оплаты выезды приёмщика заказываются бесплатно.
    r = await post(
        client, f"/api/v1/objects/{oid}/supervision/visits", w.customer, {"pack": "pack3"}
    )
    charge = r.json()
    assert charge["amount_minor"] == 22_900_00 and charge["visits"] == 3
    assert (
        await post(client, f"/api/v1/objects/{oid}/supervision/visits", w.boss, {"pack": "one"})
    ).status_code == 403
    paid = await post(
        client, f"/api/v1/fake-bank/charges/{charge['id']}/pay", w.customer, {"success": True}
    )
    assert paid.json()["status"] == "paid"
    state = (await client.get(f"/api/v1/objects/{oid}/supervision", headers=w.customer)).json()
    assert state["plan"]["visits_included"] == 3
    # Взнос за тариф и оплата приёмщика не мешают друг другу.
    assert state["plan"]["paid_minor"] == 4_900_00
    so = (
        await post(
            client, f"/api/v1/objects/{oid}/service-orders", w.customer, {"type": "acceptance"}
        )
    ).json()
    assert so["price_kop"] == 0


async def test_builder_pays_own_object(client: AsyncClient, admin: dict[str, str]) -> None:
    w = await build_world(client, admin)
    # Акция «первый объект бесплатно» проверяется в test_partners; здесь её выключаем.
    cfg = (await client.get("/api/v1/admin/partners/config", headers=admin)).json()
    r = await client.put(
        "/api/v1/admin/partners/config",
        json={**cfg, "builder_first_free": False},
        headers={**admin, **idem()},
    )
    assert r.status_code == 200, r.text
    oid = await _nadzor(client, w)
    own = {"tariff": "builder", "accept_offer": True}
    assert (
        await post(client, f"/api/v1/objects/{oid}/supervision", w.foreman, own)
    ).status_code == 403
    r = await post(
        client, f"/api/v1/objects/{oid}/supervision", w.boss, {**own, "billing": "monthly"}
    )
    assert r.status_code == 422
    plan = (await post(client, f"/api/v1/objects/{oid}/supervision", w.boss, own)).json()["plan"]
    assert plan["total_minor"] == 6_900_00
    assert (
        await post(client, f"/api/v1/objects/{oid}/supervision/pay", w.customer)
    ).status_code == 403
    await _pay(client, w.boss, f"/api/v1/objects/{oid}/supervision/pay")
    state = (await client.get(f"/api/v1/objects/{oid}/supervision", headers=w.customer)).json()
    assert state["plan"]["status"] == "paid"


def test_direct_contract_text() -> None:
    data = template.ContractData(
        address="Москва",
        customer_name="Иванов Иван",
        customer_phone="+79990000000",
        contractor_name="ООО Бригада",
        contractor_inn="7700000000",
        platform_name="Платформа",
        estimate_version=1,
        approved_on=None,
        work_kop=100_00,
        material_kop=0,
        stages=[],
    )
    bank = template.render(data)
    data.direct = True
    direct = template.render(data)
    assert "резервирует" in bank and "резервирует" not in direct
    assert "не участвует в расчётах" in direct and "напрямую" in direct
