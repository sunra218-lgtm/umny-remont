"""«Купил сам» (покупка с чеком/накладной, сводка по смете) и «Найти дешевле»."""

import json
from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.storage import LocalStorage, set_storage
from app.models import DesignMaterial
from tests.conftest import idem
from tests.scenario import World, build_world, post
from tests.test_field import photo

QR = "t=20261205T1530&s=4500.00&fn=7380440700076549&i=41955&fp=2788410712&n=1"


@pytest.fixture(autouse=True)
def media_dir(tmp_path: Path) -> None:
    set_storage(LocalStorage(str(tmp_path)))


async def _estimate(client: AsyncClient, w: World) -> tuple[str, str, str]:
    est = (
        await post(
            client, f"/api/v1/objects/{w.object_id}/estimates", w.estimator, {"type": "preliminary"}
        )
    ).json()
    url = f"/api/v1/estimates/{est['id']}/items"
    lam = await post(
        client,
        url,
        w.estimator,
        {
            "category": "material",
            "title": "Ламинат Дуб натуральный 33 класс 8 мм",
            "unit": "м²",
            "qty": "20",
            "unit_price_kop": 120_000,
        },
    )
    assert lam.status_code == 201, lam.text
    await post(
        client,
        url,
        w.estimator,
        {
            "category": "work",
            "title": "Укладка ламината",
            "unit": "м²",
            "qty": "20",
            "unit_price_kop": 50_000,
        },
    )
    full = (await client.get(f"/api/v1/estimates/{est['id']}", headers=w.estimator)).json()
    mat = next(i for i in full["items"] if i["category"] == "material")
    await post(client, f"/api/v1/estimates/{est['id']}/submit", w.estimator)
    return est["id"], mat["id"], mat["title"]


async def _buy(
    client: AsyncClient, who: dict[str, str], object_id: str, body: dict, file: bool = True
):  # type: ignore[no-untyped-def]
    files = {"doc": ("check.jpg", photo(3), "image/jpeg")} if file else None
    return await client.post(
        f"/api/v1/objects/{object_id}/own-purchases",
        data={"data": json.dumps(body)},
        files=files,
        headers={**who, **idem()},
    )


async def test_own_purchase_plan_fact(client: AsyncClient, admin: dict[str, str]) -> None:
    w = await build_world(client, admin)
    _, line_id, _ = await _estimate(client, w)

    # Заказчик покупает часть ламината сам и прикладывает фото чека.
    r = await _buy(
        client,
        w.customer,
        w.object_id,
        {
            "store": "Лемана ПРО",
            "doc_kind": "receipt",
            "items": [
                {"estimate_item_id": line_id, "qty": "12", "unit_price_kop": 110_000},
                {"title": "Подложка 3 мм", "unit": "м²", "qty": "20", "unit_price_kop": 9_000},
            ],
        },
    )
    assert r.status_code == 201, r.text
    p = r.json()
    assert p["total_kop"] == 12 * 110_000 + 20 * 9_000
    assert p["items"][0]["title"].startswith("Ламинат") and p["items"][0]["unit"] == "м²"
    assert p["doc_url"] and p["can_delete"] is True

    # Строитель (бригада объекта) вносит накладную по QR чека: сумма и дата из QR.
    r = await _buy(
        client,
        w.boss,
        w.object_id,
        {
            "store": "Петрович",
            "qr": QR,
            "items": [{"estimate_item_id": line_id, "qty": "8", "unit_price_kop": 56_250}],
        },
        file=False,
    )
    assert r.status_code == 201, r.text
    assert r.json()["total_kop"] == 450_000 and r.json()["purchased_on"] == "2026-12-05"
    # Тот же чек второй раз не внести.
    dup = await _buy(client, w.customer, w.object_id, {"store": "Петрович", "qr": QR}, file=False)
    assert dup.status_code == 409

    summary = (
        await client.get(f"/api/v1/objects/{w.object_id}/own-purchases", headers=w.customer)
    ).json()
    assert summary["own_enabled"] and summary["can_add"]
    [line] = summary["plan"]
    assert (
        line["qty"] == "20.000" and line["bought_qty"] == "20.000" and line["left_qty"] == "0.000"
    )
    assert line["bought_kop"] == 12 * 110_000 + 450_000
    assert summary["bought_total_kop"] == p["total_kop"] + 450_000
    assert len(summary["purchases"]) == 2

    # Файл чека открывается по подписанной ссылке.
    doc = await client.get(p["doc_url"])
    assert doc.status_code == 200 and doc.headers["content-type"] == "image/jpeg"

    # Чужой человек не видит и не вносит; без документа и QR — нельзя.
    assert (
        await client.get(f"/api/v1/objects/{w.object_id}/own-purchases", headers=w.stranger)
    ).status_code in (403, 404)
    assert (
        await _buy(client, w.stranger, w.object_id, {"store": "X", "total_kop": 100})
    ).status_code in (403, 404)
    nodoc = await _buy(
        client, w.customer, w.object_id, {"store": "X", "total_kop": 100}, file=False
    )
    assert nodoc.status_code == 422

    # Удалить может автор, но не другой участник.
    assert (
        await client.delete(f"/api/v1/own-purchases/{p['id']}", headers={**w.boss, **idem()})
    ).status_code == 403
    assert (
        await client.delete(f"/api/v1/own-purchases/{p['id']}", headers={**w.customer, **idem()})
    ).status_code == 204


async def test_price_search_and_switches(
    client: AsyncClient, admin: dict[str, str], engine
) -> None:  # type: ignore[no-untyped-def]
    w = await build_world(client, admin)
    _, line_id, _ = await _estimate(client, w)
    async with AsyncSession(engine, expire_on_commit=False) as db:
        for n, (title, store, price, unit) in enumerate(
            [
                (
                    "Ламинат Дуб натуральный 33 класс 8 мм, упаковка 2,2 м²",
                    "ВсеИнструменты",
                    99_000,
                    "м²",
                ),
                ("Ламинат дуб натуральный 8мм 33 класс", "Лемана ПРО", 105_000, "м²"),
                ("Ламинат Ясень серый 32 класс", "Петрович", 70_000, "м²"),
                ("Ламинат Дуб натуральный 33 класс 8 мм", "Hoff", 90_000, "шт"),
            ]
        ):
            db.add(
                DesignMaterial(
                    sku=f"t-{n}",
                    kind="laminate",
                    title=title,
                    unit=unit,
                    price_kop=price,
                    source=f"s{n}",
                    store_title=store,
                    url=f"https://shop{n}.example/p",
                )
            )
        await db.commit()

    r = await client.get(
        f"/api/v1/objects/{w.object_id}/price-search?item_id={line_id}", headers=w.customer
    )
    assert r.status_code == 200, r.text
    body = r.json()
    stores = [o["store"] for o in body["offers"]]
    # Тот же товар в м² — от дешёвого к дорогому; другой ламинат и штуки не подходят.
    assert stores == ["ВсеИнструменты", "Лемана ПРО"]
    assert body["offers"][0]["cheaper_by_kop"] == 21_000
    assert [link["title"] for link in body["links"]] == ["Яндекс Маркет", "Ozon", "Wildberries"]
    assert "%D0%9B%D0%B0%D0%BC%D0%B8%D0%BD%D0%B0%D1%82" in body["links"][0]["url"]

    # Админ выключает обе функции — они сразу недоступны.
    url = "/api/v1/admin/purchases/settings"
    assert (
        await client.put(url, json={"own_enabled": False}, headers={**w.customer, **idem()})
    ).status_code == 403
    cfg = (await client.get(url, headers=admin)).json()
    cfg.update(own_enabled=False, search_enabled=False)
    cfg["links"] = [
        {"title": "Маркет (партнёр)", "url": "https://market.yandex.ru/search?text={q}&clid=123"}
    ]
    assert (await client.put(url, json=cfg, headers={**admin, **idem()})).status_code == 200
    off = (
        await client.get(f"/api/v1/objects/{w.object_id}/own-purchases", headers=w.customer)
    ).json()
    assert (
        off["own_enabled"] is False and off["search_enabled"] is False and off["can_add"] is False
    )
    assert (
        await _buy(client, w.customer, w.object_id, {"store": "X", "total_kop": 100})
    ).status_code == 409
    assert (
        await client.get(
            f"/api/v1/objects/{w.object_id}/price-search?q=ламинат", headers=w.customer
        )
    ).status_code == 409

    cfg["search_enabled"] = True
    await client.put(url, json=cfg, headers={**admin, **idem()})
    r = await client.get(
        f"/api/v1/objects/{w.object_id}/price-search?q=ламинат дуб", headers=w.customer
    )
    assert r.status_code == 200 and r.json()["links"][0]["url"].endswith("&clid=123")
