"""Модули объекта: наборы по ролям, цена по включённым модулям, запреты выключенных модулей."""

from decimal import Decimal

from httpx import AsyncClient

from app.domain import modules as M
from app.modules.nadzor import tariffs as T
from tests.conftest import idem
from tests.scenario import build_world, post


async def _put(client: AsyncClient, who: dict[str, str], oid: str, body: dict):  # type: ignore[no-untyped-def,type-arg]
    return await client.put(f"/api/v1/objects/{oid}/modules", json=body, headers={**who, **idem()})


def test_presets_and_discounts() -> None:
    assert M.normalize(M.PRESETS["builder"], "turnkey") == ["nadzor", "inspector"]
    assert M.normalize(M.PRESETS["builder"], "nadzor") == []
    assert M.preset_of(["materials", "nadzor", "inspector"], "nadzor") == "designer"
    assert M.preset_of(["design"], "nadzor") == M.CUSTOM
    d = {k: Decimal(v) for k, v in M.DEFAULT_DISCOUNTS.items()}
    # В «Контроле» дизайна нет — за выключенный дизайн скидки нет.
    assert M.discount_pct("control", ["design"], d) == 0
    assert M.discount_pct("project", ["design"], d) == 60
    assert M.discount_pct("lux", list(M.MODULES), d) == 70
    assert M.discount_pct("project", list(M.MODULES), d) == M.MAX_DISCOUNT_PCT


def test_quote_by_modules() -> None:
    cfg = T.NadzorConfig.model_validate(T.DEFAULT_CONFIG)
    full = T.quote(cfg, "RU", "project", "once", Decimal(55))
    no_design = T.quote(cfg, "RU", "project", "once", Decimal(55), ["design"])
    assert full.once_minor == 39_900_00
    assert no_design.once_minor == 15_960_00 and no_design.full_once_minor == 39_900_00
    monthly = T.quote(cfg, "RU", "control", "monthly", Decimal(55), ["nadzor"])
    assert monthly.installment_minor == 3_920_00
    std = T.quote(cfg, "RU", "standard", "once", Decimal(60), ["inspector"])
    assert std.visits == 0 and std.discount_pct == 40


async def test_designer_preset_flow(client: AsyncClient, admin: dict[str, str]) -> None:
    w = await build_world(client, admin)
    oid = w.object_id
    r = await client.get(f"/api/v1/objects/{oid}/modules", headers=w.customer)
    assert r.json()["preset"] == "customer" and r.json()["editable"]
    assert r.json()["modules"] == list(M.MODULES)

    # Чужой не меняет состав; подрядчик тоже.
    assert (await _put(client, w.boss, oid, {"preset": "designer"})).status_code == 403

    r = await _put(client, w.customer, oid, {"preset": "designer"})
    assert r.status_code == 200, r.text
    assert r.json()["modules"] == ["materials", "nadzor", "inspector"]
    obj = (await client.get(f"/api/v1/objects/{oid}", headers=w.customer)).json()
    assert obj["modules_preset"] == "designer"

    # Дизайн в сервисе закрыт, свой проект прикладывается ссылкой.
    r = await client.put(
        f"/api/v1/objects/{oid}/design",
        json={"style": "scandi"},
        headers={**w.customer, **idem()},
    )
    assert r.status_code == 409 and r.json()["type"].endswith("module-off")
    r = await client.put(
        f"/api/v1/objects/{oid}/own-design",
        json={"url": "ftp://x"},
        headers={**w.customer, **idem()},
    )
    assert r.status_code == 422
    r = await client.put(
        f"/api/v1/objects/{oid}/own-design",
        json={"url": "https://disk.example/project.pdf", "note": "Проект Анны"},
        headers={**w.customer, **idem()},
    )
    assert r.status_code == 200 and r.json()["own_design_url"].startswith("https://")

    # В «Под ключ» приёмку и контроль не выключить.
    r = await _put(client, w.customer, oid, {"modules": []})
    assert r.json()["modules"] == ["nadzor", "inspector"]
    assert r.json()["preset"] == "builder"


async def test_nadzor_price_and_lock(client: AsyncClient, admin: dict[str, str]) -> None:
    w = await build_world(client, admin)
    oid = w.object_id
    r = await client.put(
        f"/api/v1/objects/{oid}/work-model",
        json={"work_model": "nadzor"},
        headers={**w.customer, **idem()},
    )
    assert r.status_code == 200
    body = {"tariff": "project", "accept_offer": True}
    plan = (await post(client, f"/api/v1/objects/{oid}/supervision", w.customer, body)).json()[
        "plan"
    ]
    assert plan["total_minor"] == 39_900_00
    # Выключили дизайн до оплаты — цена пересчиталась.
    await _put(client, w.customer, oid, {"preset": "designer"})
    sv = (await client.get(f"/api/v1/objects/{oid}/supervision", headers=w.customer)).json()
    assert sv["plan"]["total_minor"] == 15_960_00

    # Выезды специалиста выключены: заказать нельзя.
    await _put(client, w.customer, oid, {"modules": ["materials", "nadzor"]})
    r = await post(
        client, f"/api/v1/objects/{oid}/service-orders", w.customer, {"type": "acceptance"}
    )
    assert r.status_code == 409 and r.json()["type"].endswith("module-off")

    # После оплаты состав меняет только админ.
    pay = (await post(client, f"/api/v1/objects/{oid}/supervision/pay", w.customer)).json()
    await post(client, f"/api/v1/fake-bank/charges/{pay['id']}/pay", w.customer, {"success": True})
    r = await _put(client, w.customer, oid, {"preset": "customer"})
    assert r.status_code == 409 and r.json()["type"].endswith("modules-locked")
    assert (await _put(client, admin, oid, {"preset": "customer"})).status_code == 200

    # Вернулись в «Под ключ» нельзя (оплачено), но контроль без модуля «Контроль» скрыт.
    await _put(client, admin, oid, {"preset": "builder"})
    sv = (await client.get(f"/api/v1/objects/{oid}/supervision", headers=w.customer)).json()
    assert sv["signals"] == []


async def test_preset_on_create(client: AsyncClient, admin: dict[str, str]) -> None:
    w = await build_world(client, admin)
    r = await post(
        client,
        "/api/v1/objects",
        w.customer,
        {"address_text": "Москва, ул. Старая, д. 2", "work_model": "nadzor", "preset": "builder"},
    )
    assert r.status_code == 201, r.text
    assert r.json()["modules"] == [] and r.json()["modules_preset"] == "builder"
