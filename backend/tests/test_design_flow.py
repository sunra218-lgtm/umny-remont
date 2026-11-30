"""Сквозной путь дизайна: каталог магазина из фида, прайсы бригад, сравнение бригад,
смета на утверждение и корзина материалов из дизайна."""

import io
from pathlib import Path

import httpx
import pytest
from httpx import AsyncClient
from openpyxl import Workbook, load_workbook
from sqlalchemy import select, text

from app.core.db import get_session
from app.models import Notification, StoreFeed
from app.modules.catalog.pricelists import design_works
from app.modules.design import service, stores
from tests.conftest import idem, login
from tests.scenario import build_world, post

FEED = (Path(__file__).parents[1] / "app" / "seed_data" / "test_store.yml").read_bytes()
MANAGER = "+79160000031"


def test_demo_feed_parsed() -> None:
    parsed = stores.parse_yml(FEED)
    fields = {o.external_id: stores.to_material_fields(o) for o in parsed.offers}
    # Клей, ручка и отдельный смеситель — не отделка дизайн-проекта.
    assert fields["2001"] is None and fields["2002"] is None and fields["1903"] is None
    lam = fields["1001"]
    assert lam is not None and lam["kind"] == "laminate"
    # 2650 ₽ за упаковку 2,13 м² → цена за м²
    assert lam["price_kop"] == round(265000 / 2.13) and lam["pack_size"] == 2.13
    assert lam["pack_title"] == "упак. 2,13 м²"
    paint = fields["1401"]
    assert paint is not None and paint["unit"] == "л" and paint["price_kop"] == 61000
    plinth = fields["1601"]
    assert plinth is not None and plinth["pack_size"] == 2.4 and plinth["price_kop"] == 69000
    assert fields["1101"]["pattern"] == "herringbone"  # type: ignore[index]
    assert fields["1302"]["pattern"] == "brick"  # type: ignore[index]
    assert fields["1005"]["in_stock"] is False  # type: ignore[index]
    assert {f["kind"] for f in fields.values() if f} == set(stores.DEFAULTS)


def test_bad_feed_rejected() -> None:
    with pytest.raises(stores.FeedError):
        stores.parse_yml(b"<html>not a feed")
    evil = (
        b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/passwd">]>'
        b"<yml_catalog><shop><offers/></shop></yml_catalog>"
    )
    with pytest.raises(stores.FeedError):
        stores.parse_yml(evil)


def test_table_template_roundtrip() -> None:
    parsed = stores.parse_table(stores.table_template(), "katalog.xlsx")
    assert len(parsed.offers) == 2
    lam, paint = (stores.to_material_fields(o) for o in parsed.offers)
    assert lam and lam["kind"] == "laminate" and lam["price_kop"] == round(289000 / 2.13)
    assert lam["styles"] == ["scandi", "japandi"] and lam["url"].startswith("https://")
    assert paint and paint["kind"] == "paint" and paint["price_kop"] == 61000


def _price_xlsx(rows: list[tuple[str, str, float | None]]) -> bytes:
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.append(["Наименование работы", "Ед. изм.", "Цена, ₽"])
    for r in rows:
        ws.append(list(r))
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


async def _upload(client: AsyncClient, url: str, h: dict[str, str], name: str, data: bytes):  # type: ignore[no-untyped-def]
    return await client.post(
        url, files={"file": (name, data, "application/octet-stream")}, headers={**h, **idem()}
    )


async def test_store_feed_import(client: AsyncClient, admin: dict[str, str], engine) -> None:  # type: ignore[no-untyped-def]
    w = await build_world(client, admin)
    r = await post(client, "/api/v1/design/stores", w.customer, {"title": "Магазин"})
    assert r.status_code == 403
    r = await post(
        client, "/api/v1/design/stores", admin, {"title": "Строймаркет", "url": "http://x.ru/f"}
    )
    assert r.status_code == 422
    r = await post(client, "/api/v1/design/stores", admin, {"title": "Строймаркет"})
    assert r.status_code == 201, r.text
    store = r.json()
    assert store["code"] == "stroimarket"

    r = await _upload(client, f"/api/v1/design/stores/{store['id']}/upload", admin, "f.yml", FEED)
    assert r.status_code == 200, r.text
    first = r.json()
    assert first["added"] == 35 and first["skipped"] == 3 and first["store"]["items"] == 35

    mats = (await client.get("/api/v1/design/materials?kind=laminate", headers=w.customer)).json()
    shop = [m for m in mats if m["source"] == "stroimarket"]
    assert shop and all(m["store_title"] == "Строймаркет" for m in shop)

    # Повторная загрузка без товара 1001: он прячется, остальные обновляются.
    trimmed = FEED.replace(b'<offer id="1001"', b'<offer id="1001x"')
    r = await _upload(
        client, f"/api/v1/design/stores/{store['id']}/upload", admin, "f.yml", trimmed
    )
    again = r.json()
    assert again["added"] == 1 and again["updated"] == 34 and again["hidden"] == 1

    # Обновление по адресу фида: забираем по https.
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host == "shop.example"
        return httpx.Response(200, content=FEED)

    async for db in get_session():
        feed = (await db.execute(select(StoreFeed))).scalar_one()
        feed.url = "https://shop.example/feed.yml"
        st = await stores.refresh_feed(db, feed, httpx.MockTransport(handler))
        await db.commit()
        assert st.updated == 35 and st.hidden == 1
        feed.url = "https://shop.example/missing.yml"
        with pytest.raises(stores.FeedError):
            await stores.refresh_feed(db, feed, httpx.MockTransport(lambda r: httpx.Response(404)))
        await db.commit()
        assert "404" in (feed.last_result or {}).get("error", "")

    # Отключили магазин — его товары больше не предлагаются.
    r = await client.patch(
        f"/api/v1/design/stores/{store['id']}",
        json={"is_active": False},
        headers={**admin, **idem()},
    )
    assert r.status_code == 200 and r.json()["items"] == 0


async def test_design_to_estimate_and_cart(  # type: ignore[no-untyped-def]
    client: AsyncClient, admin: dict[str, str], engine
) -> None:
    async for db in get_session():
        await service.seed_materials(db)
    w = await build_world(client, admin, contractor=False)
    await post(
        client,
        f"/api/v1/organizations/{w.platform_org_id}/members",
        admin,
        {"phone": MANAGER, "role": "procurement_manager"},
    )
    manager = await login(client, MANAGER)
    base = f"/api/v1/objects/{w.object_id}/design"

    # Бригада скачивает шаблон прайса: в нём все работы дизайн-проекта.
    url = f"/api/v1/orgs/{w.org_id}/price-list"
    assert (await client.get(f"{url}/template.xlsx", headers=w.customer)).status_code == 403
    r = await client.get(f"{url}/template.xlsx", headers=w.boss)
    assert r.status_code == 200
    ws = load_workbook(io.BytesIO(r.content)).active
    titles = [row[0] for row in ws.iter_rows(min_row=2, values_only=True)]  # type: ignore[union-attr]
    assert titles == [t for t, _u, _r in design_works()]

    # Ставит свои цены (на 10 % дороже ориентира), одну работу оставляет без цены.
    works = design_works()
    # Без цены — работа, которая точно есть в дизайне (монтаж плинтуса).
    rows = [(t, u, None if t == "Монтаж плинтуса" else rub * 1.1) for t, u, rub in works]
    r = await _upload(client, f"{url}/import-xlsx", w.customer, "p.xlsx", _price_xlsx(rows))
    assert r.status_code == 403
    r = await _upload(client, f"{url}/import-xlsx", w.estimator, "p.xlsx", _price_xlsx(rows))
    assert r.status_code == 200, r.text
    pl = r.json()
    assert pl["imported"] == len(works) - 1 and pl["skipped"] == 1
    assert pl["price_list"]["design_covered"] == len(works) - 1
    # Прайс бригады не попадает в общий справочник платформы.
    common = (await client.get("/api/v1/price-items", headers=w.estimator)).json()
    assert all(i["unit_price_kop"] != round(works[0][2] * 110) for i in common)

    r = await client.put(
        base, json={"style": "scandi", "rooms_count": 2}, headers={**w.customer, **idem()}
    )
    assert r.status_code == 200, r.text
    assert r.json()["handoff"] is None and r.json()["pricing_org_id"] is None

    # Сравнение бригад: по её прайсу работы дороже ориентира.
    plain = (await client.get(f"{base}/estimate", headers=w.customer)).json()
    assert plain["works_by_brigade"] == 0
    offers = (await client.get(f"{base}/brigades", headers=w.customer)).json()
    assert [o["org_id"] for o in offers] == [w.org_id]
    assert offers[0]["works_kop"] > plain["works_kop"] and not offers[0]["chosen"]

    r = await client.put(
        f"{base}/pricing", json={"org_id": w.org_id}, headers={**w.customer, **idem()}
    )
    assert r.status_code == 200 and r.json()["pricing_org_name"] == "ООО «Ремонт»"
    est = (await client.get(f"{base}/estimate", headers=w.customer)).json()
    assert est["pricing_org_id"] == w.org_id
    # Одну работу бригада не оценила — она считается по ориентиру платформы.
    assert 0 < est["works_by_brigade"] < est["works_total"]
    assert est["works_kop"] == offers[0]["works_kop"]

    # Собираем смету и корзину.
    # Бригада без объекта его не видит.
    r = await post(client, f"{base}/handoff", w.foreman, {})
    assert r.status_code == 404
    r = await post(client, f"{base}/handoff", w.customer, {})
    assert r.status_code == 200, r.text
    res = r.json()
    assert res["estimate_id"] and res["order_id"] and res["notes"] == []
    h = res["project"]["handoff"]
    assert h["estimate_status"] == "submitted" and h["order_status"] == "draft" and not h["stale"]
    assert h["estimate_total_kop"] == est["total_kop"]

    smeta = (await client.get(f"/api/v1/estimates/{res['estimate_id']}", headers=w.customer)).json()
    assert smeta["type"] == "preliminary" and smeta["can_approve"]
    assert smeta["total_work_kop"] == est["works_kop"]
    assert smeta["total_material_kop"] == est["materials_kop"]

    # Корзину сначала проверяет менеджер закупок; заказчику черновик не виден.
    order_url = f"/api/v1/purchase-orders/{res['order_id']}"
    assert (await client.get(order_url, headers=w.customer)).status_code == 404
    order = (await client.get(order_url, headers=manager)).json()
    finish = sum(line["total_kop"] for line in est["lines"] if line["kind"] == "material")
    # Корзина — целыми упаковками по цене упаковки: сумма та же с точностью до копеек.
    assert abs(order["total_kop"] - finish) <= 10 * len(order["items"])
    assert any("упак." in i["title"] for i in order["items"])
    assert "дизайн-проекта" in order["comment"]
    async for db in get_session():
        sent = (
            (await db.execute(select(Notification).where(Notification.template == "design_order")))
            .scalars()
            .all()
        )
        assert len(sent) == 1

    # Повторная сборка без изменений: та же корзина, новая версия сметы.
    r2 = (await post(client, f"{base}/handoff", w.customer, {})).json()
    assert r2["order_id"] == res["order_id"] and r2["estimate_id"] != res["estimate_id"]

    # Меняем отделку — собранное устарело.
    mats = (await client.get("/api/v1/design/materials?kind=parquet", headers=w.customer)).json()
    r = await client.put(
        f"{base}/rooms/r1/floor",
        json={"material_id": mats[0]["id"]},
        headers={**w.customer, **idem()},
    )
    assert r.json()["handoff"]["stale"] is True

    # Корзина ушла заказчику — пересобрать её нельзя, пока он не откажется.
    async with engine.begin() as conn:
        await conn.execute(
            text("UPDATE purchase_orders SET status = 'proposed', proposed_at = now()")
        )
    r3 = (await post(client, f"{base}/handoff", w.customer, {})).json()
    assert r3["order_id"] is None and "ждёт вашего подтверждения" in r3["notes"][0]

    # Заказчик подтвердил и оплатил корзину в резерв — дизайн больше не просит «оплатите».
    oid = res["order_id"]
    confirmed = (await post(client, f"/api/v1/purchase-orders/{oid}/confirm", w.customer)).json()
    pid = confirmed["payment"]["id"]
    await post(client, f"/api/v1/fake-bank/payments/{pid}/pay", w.customer, {})
    h = (await client.get(base, headers=w.customer)).json()["handoff"]
    assert h["order_status"] == "paid"

    # Подрядчик объекта выбран — работы считаются по его прайсу, выбрать другого нельзя.
    await client.put(
        f"/api/v1/objects/{w.object_id}/contractor",
        json={"contractor_org_id": w.org_id},
        headers={**admin, **idem()},
    )
    r = await client.put(f"{base}/pricing", json={"org_id": None}, headers={**w.customer, **idem()})
    assert r.status_code == 409


async def test_gone_material_blocks_handoff(  # type: ignore[no-untyped-def]
    client: AsyncClient, admin: dict[str, str], engine
) -> None:
    async for db in get_session():
        await service.seed_materials(db)
    w = await build_world(client, admin)
    base = f"/api/v1/objects/{w.object_id}/design"
    p = (await client.put(base, json={"style": "loft"}, headers={**w.customer, **idem()})).json()
    floor = p["selections"]["r1"]["floor"]
    async with engine.begin() as conn:
        await conn.execute(
            text("UPDATE design_materials SET is_active = false WHERE id = :id"), {"id": floor}
        )
    p = (await client.get(base, headers=w.customer)).json()
    assert "r1:floor" in p["unavailable"]
    est = (await client.get(f"{base}/estimate", headers=w.customer)).json()
    assert any("больше не продаётся" in x for x in est["warnings"])
    r = await post(client, f"{base}/handoff", w.customer, {})
    assert r.status_code == 409 and r.json()["type"].endswith("materials-gone")


async def test_security_systems_in_design(  # type: ignore[no-untyped-def]
    client: AsyncClient, admin: dict[str, str], engine
) -> None:
    """Системы безопасности: галочкой в дизайн-проект → в оценку, смету и корзину."""
    async for db in get_session():
        await service.seed_materials(db)
    w = await build_world(client, admin, contractor=False)
    base = f"/api/v1/objects/{w.object_id}/design"
    r = await client.put(
        base, json={"style": "scandi", "rooms_count": 2}, headers={**w.customer, **idem()}
    )
    p = r.json()
    assert p["security"] == []
    offer = {o["key"]: o for o in p["security_offer"]}
    assert set(offer) == {"leak", "smoke", "alarm", "cctv", "lock", "intercom"}
    assert all(o["total_kop"] > 0 and not o["selected"] and o["items"] for o in offer.values())
    plain = (await client.get(f"{base}/estimate", headers=w.customer)).json()
    assert plain["security_kop"] == 0

    # Неизвестная система — отказ; бригада добавлять не может.
    r = await client.put(
        f"{base}/security", json={"systems": ["laser"]}, headers={**w.customer, **idem()}
    )
    assert r.status_code == 422
    r = await client.put(
        f"{base}/security", json={"systems": ["leak"]}, headers={**w.foreman, **idem()}
    )
    assert r.status_code in (403, 404)

    version = p["version"]
    r = await client.put(
        f"{base}/security",
        json={"systems": ["smoke", "leak", "alarm"]},
        headers={**w.customer, **idem()},
    )
    assert r.status_code == 200, r.text
    p = r.json()
    assert p["security"] == ["leak", "smoke", "alarm"] and p["version"] == version + 1
    est = (await client.get(f"{base}/estimate", headers=w.customer)).json()
    want = sum(o["total_kop"] for k, o in offer.items() if k in ("leak", "smoke", "alarm"))
    assert est["security_kop"] == want
    assert est["total_kop"] == plain["total_kop"] + want
    sec = [x for x in est["lines"] if x["group"] == "security"]
    # 2 комнаты + кухня + санузел + прихожая: датчики протечки 2×1 + 1, дыма 2 + 1.
    by_title = {x["title"]: x for x in sec}
    assert by_title["Датчик протечки проводной"]["qty"] == 3
    assert by_title["Датчик дыма автономный с Wi-Fi"]["qty"] == 3
    assert by_title["Установка охранного датчика"]["qty"] == 4  # дверь + 3 датчика движения
    assert {x["room"] for x in sec} == {
        "Защита от протечек",
        "Датчики дыма и температуры",
        "Охранная сигнализация",
    }

    # В смету и корзину — вместе с отделкой.
    res = (await post(client, f"{base}/handoff", w.customer, {})).json()
    smeta = (await client.get(f"/api/v1/estimates/{res['estimate_id']}", headers=w.customer)).json()
    assert smeta["total_work_kop"] + smeta["total_material_kop"] == est["total_kop"]

    # Убрали систему — собранное устарело, оценка снова без неё.
    r = await client.put(
        f"{base}/security", json={"systems": ["leak"]}, headers={**w.customer, **idem()}
    )
    assert r.json()["handoff"]["stale"] is True
    est2 = (await client.get(f"{base}/estimate", headers=w.customer)).json()
    assert est2["security_kop"] == offer["leak"]["total_kop"]
