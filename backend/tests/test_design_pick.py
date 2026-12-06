"""Удобный подбор отделки: карточка товара, двери комплектом, утверждение позиций заказчиком."""

from pathlib import Path

from httpx import AsyncClient

from app.core.db import get_session
from app.models import DesignMaterial
from app.modules.design import service, stores
from tests.conftest import idem
from tests.scenario import build_world

FEED = (Path(__file__).parents[1] / "app" / "seed_data" / "test_store.yml").read_bytes()


async def _seed() -> None:
    async for db in get_session():
        await service.seed_materials(db)
        await service.seed_specs(db)
        return


async def _put(client: AsyncClient, url: str, h: dict[str, str], body):  # type: ignore[no-untyped-def]
    return await client.put(url, json=body, headers={**h, **idem()})


def _door(title: str, specs: dict[str, str] | None = None) -> DesignMaterial:
    return DesignMaterial(kind="door", title=title, specs=specs or {})


def test_door_widths_and_kit() -> None:
    m = _door("Дверь", {"Ширина полотна": "600, 700, 800 мм", "Комплектация": "полотно, коробка"})
    assert service.door_widths(m) == [60, 70, 80]
    assert service.door_kit_included(m) == ["frame"]
    assert service.door_widths(_door("Дверь Х 2000х800 мм")) == [80]
    assert service.door_widths(_door("Дверь 80")) == []  # без мм в названии не гадаем
    assert service.door_widths(_door("Дверь", {"Ширина": "80 см"})) == [80]
    assert service.door_kit_included(_door("Дверь гладкая с коробкой")) == ["frame"]
    assert service.door_kit_included(_door("Дверь без коробки")) == []
    assert service.door_kit_included(_door("Дверь скрытая под покраску")) == ["trim"]


def test_feed_card_fields() -> None:
    parsed = stores.parse_yml(
        """<yml_catalog><shop><offers>
        <offer id="7" available="true"><name>Дверь межкомнатная белая</name><price>9900</price>
        <categoryId>1</categoryId><vendorCode>AB-12</vendorCode>
        <description>&lt;p&gt;Белая &lt;b&gt;эмаль&lt;/b&gt;&lt;/p&gt;</description>
        <picture>https://s.ru/1.jpg</picture><picture>http://s.ru/2.jpg</picture>
        <picture>https://s.ru/3.jpg</picture>
        <param name="Ширина полотна" unit="мм">700, 800</param>
        <param name="Стиль">минимализм</param></offer>
        </offers></shop></yml_catalog>""".encode()
    )
    f = stores.to_material_fields(parsed.offers[0])
    assert f is not None and f["kind"] == "door"
    assert f["vendor_code"] == "AB-12" and f["description"] == "Белая эмаль"
    assert f["images"] == ["https://s.ru/1.jpg", "https://s.ru/3.jpg"]
    assert f["image_url"] == "https://s.ru/1.jpg"
    assert f["specs"] == {"Ширина полотна": "700, 800 мм"}  # «Стиль» — служебный
    # Excel: артикул, описание и характеристики.
    table = stores.parse_table(stores.table_template(), "katalog.xlsx")
    lam = stores.to_material_fields(table.offers[0])
    assert lam is not None and lam["vendor_code"] == "100200"
    assert lam["specs"]["Толщина"] == "8 мм" and lam["specs"]["Цвет"] == "дуб"
    assert lam["description"].startswith("Влагостойкий")
    # Демо-магазин: у дверей есть размеры и комплектация.
    demo = {o.external_id: stores.to_material_fields(o) for o in stores.parse_yml(FEED).offers}
    assert demo["1501"]["specs"]["Комплектация"] == "полотно, коробка"  # type: ignore[index]


async def test_pick_card_door_and_approve(client: AsyncClient, admin: dict[str, str]) -> None:
    await _seed()
    w = await build_world(client, admin)
    base = f"/api/v1/objects/{w.object_id}/design"
    p = (await _put(client, base, w.customer, {"style": "scandi", "rooms_count": 2})).json()
    assert p["approved"] == {}
    assert p["door_opts"]["bath"]["width"] == 60 and p["door_opts"]["r1"]["width"] == 80
    assert "hall" not in p["door_opts"]  # в прихожей своей двери нет

    # Карточка товара: артикул, характеристики, описание, размеры двери.
    cat = (await client.get("/api/v1/design/materials?kind=door", headers=w.customer)).json()
    white = next(m for m in cat if m["sku"] == "DOOR-WHITE-FLAT")
    assert white["vendor_code"] == "DOOR-WHITE-FLAT" and white["description"]
    assert white["door_widths"] == [60, 70, 80, 90] and white["kit_included"] == ["frame"]
    info = (await client.get("/api/v1/design/info", headers=w.customer)).json()
    assert info["door_widths"] == [60, 70, 80, 90] and "frame" in info["door_kit"]

    # Дверь в смете — комплектом: полотно, наличники, фурнитура (коробка уже в двери).
    r = await _put(client, f"{base}/rooms/r1/door", w.customer, {"material_id": white["id"]})
    v = r.json()["version"]
    est = (await client.get(f"{base}/estimate", headers=w.customer)).json()
    door = [x for x in est["lines"] if x["room_key"] == "r1" and x["slot"] == "door"]
    titles = [x["title"] for x in door if x["kind"] == "material"]
    assert titles[0].endswith(", 80 см")
    assert any(t.startswith("Наличники") for t in titles)
    assert any(t.startswith("Фурнитура") for t in titles)
    assert not any(t.startswith("Коробка") or t.startswith("Доборы") for t in titles)

    # Заказчик выбирает ширину 90, правое открывание и доборы.
    r = await _put(
        client,
        f"{base}/doors/r1",
        w.customer,
        {"width": 90, "side": "right", "extension": True},
    )
    assert r.status_code == 200, r.text
    p = r.json()
    assert p["door_opts"]["r1"] == {"width": 90, "side": "right", "extension": True, "set": True}
    assert p["version"] == v + 1
    est = (await client.get(f"{base}/estimate", headers=w.customer)).json()
    titles = [x["title"] for x in est["lines"] if x["room_key"] == "r1" and x["kind"] == "material"]
    assert any(t.endswith("90 см, правое открывание") for t in titles)
    assert any(t.startswith("Доборы") for t in titles)
    for bad in ({"width": 75}, {"width": 80, "side": "up"}):
        assert (await _put(client, f"{base}/doors/r1", w.customer, bad)).status_code == 422
    assert (await _put(client, f"{base}/doors/hall", w.customer, {"width": 80})).status_code == 422
    assert (await _put(client, f"{base}/doors/r1", w.foreman, {"width": 80})).status_code == 403

    # Утверждение: одна позиция, комната, всё.
    r = await _put(client, f"{base}/approve", w.customer, {"room_key": "r1", "slot": "floor"})
    assert r.status_code == 200, r.text
    assert r.json()["approved"] == {"r1": ["floor"]}
    p = (await _put(client, f"{base}/approve", w.customer, {"room_key": "r1"})).json()
    assert p["approved"]["r1"] == sorted(p["selections"]["r1"])
    assert p["version"] == v + 1  # утверждение смету не меняет
    p = (await _put(client, f"{base}/approve", w.customer, {})).json()
    assert all(sorted(p["approved"][k]) == sorted(s) for k, s in p["selections"].items())
    assert (await _put(client, f"{base}/approve", w.foreman, {})).status_code == 403

    # Замена товара снимает утверждение этой позиции; выбор в карточке сразу утверждает.
    other = next(m for m in cat if m["id"] != p["selections"]["r1"]["door"])
    p = (
        await _put(client, f"{base}/rooms/r1/door", w.customer, {"material_id": other["id"]})
    ).json()
    assert "door" not in p["approved"]["r1"] and "floor" in p["approved"]["r1"]
    p = (
        await _put(
            client,
            f"{base}/rooms/r1/door",
            w.customer,
            {"material_id": white["id"], "approve": True},
        )
    ).json()
    assert "door" in p["approved"]["r1"]
    # Поменяли размер двери — дверь нужно утвердить заново.
    p = (await _put(client, f"{base}/doors/r1", w.customer, {"width": 80})).json()
    assert "door" not in p["approved"]["r1"]
    # Снять утверждение.
    p = (
        await _put(client, f"{base}/approve", w.customer, {"room_key": "r1", "approved": False})
    ).json()
    assert "r1" not in p["approved"]
    assert (
        await _put(client, f"{base}/approve", w.customer, {"room_key": "nope"})
    ).status_code == 404


async def test_pick_switches(client: AsyncClient, admin: dict[str, str]) -> None:
    """Утверждение и двери комплектом админ включает и выключает в «Функциях»."""
    await _seed()
    w = await build_world(client, admin)
    base = f"/api/v1/objects/{w.object_id}/design"
    await _put(client, base, w.customer, {"style": "scandi", "rooms_count": 2})
    assert (await client.get("/api/v1/admin/design/pick", headers=w.customer)).status_code == 403
    assert (await client.get("/api/v1/admin/design/pick", headers=admin)).json() == {
        "approval": True,
        "door_kit": True,
    }
    await _put(client, f"{base}/approve", w.customer, {})
    r = await _put(
        client, "/api/v1/admin/design/pick", admin, {"approval": False, "door_kit": False}
    )
    assert r.json() == {"approval": False, "door_kit": False}
    info = (await client.get("/api/v1/design/info", headers=w.customer)).json()
    assert info["pick"] == {"approval": False, "door_kit": False}
    p = (await client.get(base, headers=w.customer)).json()
    assert p["approved"] == {} and p["door_opts"] == {}
    r = await _put(client, f"{base}/approve", w.customer, {})
    assert r.status_code == 409 and r.json()["type"].endswith("feature-off")
    assert (await _put(client, f"{base}/doors/r1", w.customer, {"width": 80})).status_code == 409
    est = (await client.get(f"{base}/estimate", headers=w.customer)).json()
    titles = [x["title"] for x in est["lines"] if x["slot"] == "door" and x["kind"] == "material"]
    assert titles and not any(t.startswith(("Наличники", "Фурнитура")) for t in titles)
    assert not any(t.endswith(" см") for t in titles)
    # Включили обратно — прежние утверждения на месте.
    await _put(client, "/api/v1/admin/design/pick", admin, {"approval": True, "door_kit": True})
    p = (await client.get(base, headers=w.customer)).json()
    assert p["approved"] and p["door_opts"]
