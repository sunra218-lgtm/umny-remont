"""«Заезжай и живи»: комплект по комнатам, партнёры по категориям, модуль объекта,
предложение после приёмки, передача менеджеру."""

import json

from httpx import AsyncClient
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.domain import modules as M
from app.domain.movein import TEMPLATES, partner_link, tier_price_kop
from app.models import MoveinKit, Notification, RepairObject
from app.modules.ai import privacy
from app.modules.movein import config as C
from app.modules.movein import service
from tests.conftest import idem, login
from tests.scenario import CUSTOMER, build_world, post

API = "/api/v1"

PARTNER = {
    "name": "ДомТекстиль",
    "categories": ["textile", "decor"],
    "link_template": "https://shop.example/search?q={q}&utm_source=moonra",
    "ad_label": "Реклама. ООО «ДомТекстиль», ИНН 7700000000, erid: 2Vtzqx",
    "perk": "Скидка 10 % клиентам moonra",
    "note": "Комиссия 8 %",
}


def test_templates_and_prices() -> None:
    assert "movein" in M.MODULES and "movein" in M.PRESETS["customer"]
    assert "movein" not in M.PRESETS["designer"]
    for items in TEMPLATES.values():
        assert items
    # Постельное бельё и полотенца — часть «готовой к жизни» квартиры.
    titles = [t["title"] for t in TEMPLATES["bedroom"] + TEMPLATES["bathroom"]]
    assert any("постельного" in t for t in titles) and any("полотенце" in t for t in titles)
    f = C.MoveinConfig().tier_factors
    assert tier_price_kop(35_000, "base", f) == 3_500_000
    assert tier_price_kop(35_000, "comfort", f) == 6_300_000
    assert (
        partner_link("https://x.ru/s?q={q}", "Диван 3")
        == "https://x.ru/s?q=%D0%94%D0%B8%D0%B2%D0%B0%D0%BD+3"
    )
    assert partner_link("https://x.ru/ref123", "Диван") == "https://x.ru/ref123"


def test_furnished_prompt() -> None:
    brief = privacy.brief_for_ai("scandi", {"type": "bedroom", "area_m2": 14, "finishes": {}})
    brief["furnish"] = ["Кровать 160×200", "Шкаф-купе"]
    assert "Кровать 160×200; Шкаф-купе" in privacy.prompt_en(brief)
    assert "мебель: кровать 160×200, шкаф-купе" in privacy.prompt_ru(brief).lower()
    # Без комплекта текст картинки дизайна не меняется.
    del brief["furnish"]
    assert "Fully furnished" not in privacy.prompt_en(brief)


async def test_kit_flow(client: AsyncClient, admin: dict[str, str]) -> None:
    w = await build_world(client, admin)
    oid = w.object_id

    r = await post(client, f"{API}/admin/movein/partners", admin, PARTNER)
    assert r.status_code == 201, r.text
    pid = r.json()[0]["id"]
    assert r.json()[0]["example_link"].startswith("https://shop.example/search?q=")
    assert (
        await post(client, f"{API}/admin/movein/partners", w.customer, PARTNER)
    ).status_code == 403

    r = await client.get(f"{API}/objects/{oid}/movein", headers=w.customer)
    assert r.status_code == 200, r.text
    assert r.json()["enabled"] and r.json()["rooms"] == [] and not r.json()["offer"]
    # Бригаде подборка заказчика не видна.
    assert (await client.get(f"{API}/objects/{oid}/movein", headers=w.boss)).status_code == 403

    r = await post(client, f"{API}/objects/{oid}/movein", w.customer, {"tier": "comfort"})
    assert r.status_code == 200, r.text
    kit = r.json()
    # Дизайна нет — типовая квартира: гостиная, спальня, кухня, санузел, прихожая.
    assert [x["key"] for x in kit["rooms"]] == [
        "living",
        "bedroom",
        "kitchen",
        "bathroom",
        "hallway",
    ]
    assert kit["total_kop"] == sum(x["total_kop"] for x in kit["rooms"]) > 0
    bedroom = next(x for x in kit["rooms"] if x["key"] == "bedroom")
    linen = next(i for i in bedroom["items"] if "постельного" in i["title"])
    assert linen["partner"] == "ДомТекстиль" and linen["has_link"] and linen["qty"] == 2
    assert linen["ad_label"].startswith("Реклама.")
    sofa = next(i for i in kit["rooms"][0]["items"] if i["title"].startswith("Диван"))
    assert sofa["partner"] is None and not sofa["has_link"]  # партнёра по мебели пока нет
    assert sofa["price_kop"] == 6_300_000

    r = await post(client, f"{API}/movein/items/{linen['id']}/go", w.customer)
    assert r.json()["url"].startswith("https://shop.example/search?q=")
    r = await client.get(f"{API}/admin/movein/partners", headers=admin)
    assert r.json()[0]["clicks"] == 1 and r.json()[0]["items"] > 0

    # Заказчик утверждает позицию и добавляет свою; пересборка «Базовым» их не трогает.
    r = await client.put(
        f"{API}/movein/items/{sofa['id']}",
        json={"state": "approved"},
        headers={**w.customer, **idem()},
    )
    assert r.status_code == 200, r.text
    r = await post(
        client,
        f"{API}/objects/{oid}/movein/items",
        w.customer,
        {"room_key": "living", "category": "decor", "title": "Постер с котом", "price_kop": 250000},
    )
    assert r.status_code == 201, r.text
    r = await post(client, f"{API}/objects/{oid}/movein", w.customer, {"tier": "base"})
    living = r.json()["rooms"][0]
    titles = [i["title"] for i in living["items"]]
    assert titles.count("Диван трёхместный") == 1 and "Постер с котом" in titles
    sofa2 = next(i for i in living["items"] if i["title"] == "Диван трёхместный")
    assert sofa2["price_kop"] == 6_300_000 and sofa2["state"] == "approved"
    armchair = next(i for i in living["items"] if i["title"] == "Кресло")
    assert armchair["price_kop"] == 1_500_000
    assert r.json()["approved_kop"] == 6_300_000 + 250_000

    # Выключили партнёра — ссылки на него пропадают.
    r = await client.put(
        f"{API}/admin/movein/partners/{pid}",
        json={**PARTNER, "is_active": False},
        headers={**admin, **idem()},
    )
    assert r.status_code == 200
    r = await client.get(f"{API}/objects/{oid}/movein", headers=w.customer)
    bedroom = next(x for x in r.json()["rooms"] if x["key"] == "bedroom")
    assert not any(i["has_link"] for i in bedroom["items"])
    assert r.json()["partners"] == []

    # Весь комплект — менеджеру: заказ мебели «Люкс» из утверждённых позиций.
    r = await post(client, f"{API}/objects/{oid}/movein/manager", w.customer)
    assert r.status_code == 200, r.text
    assert r.json()["order"]["status"] == "requested"
    orders = (await client.get(f"{API}/objects/{oid}/furniture-orders", headers=w.customer)).json()
    assert len(orders) == 1 and len(orders[0]["lines"]) == 2
    assert (
        await post(client, f"{API}/objects/{oid}/movein/manager", w.customer)
    ).status_code == 409
    queue = (await client.get(f"{API}/lux/orders", headers=admin)).json()
    assert queue[0]["id"] == orders[0]["id"]


async def test_module_and_switches(client: AsyncClient, admin: dict[str, str]) -> None:
    w = await build_world(client, admin)
    oid = w.object_id
    mods = (await client.get(f"{API}/objects/{oid}/modules", headers=w.customer)).json()
    assert "movein" in mods["modules"]
    r = await client.put(
        f"{API}/objects/{oid}/modules",
        json={"modules": ["design", "materials", "nadzor", "inspector"]},
        headers={**w.customer, **idem()},
    )
    assert r.json()["preset"] == "custom"
    r = await client.get(f"{API}/objects/{oid}/movein", headers=w.customer)
    assert not r.json()["enabled"]
    r = await post(client, f"{API}/objects/{oid}/movein", w.customer, {"tier": "base"})
    assert r.status_code == 409 and r.json()["type"].endswith("module-off")

    # Модуль включили обратно, но функцию выключил админ.
    await client.put(
        f"{API}/objects/{oid}/modules",
        json={"preset": "customer"},
        headers={**w.customer, **idem()},
    )
    cfg = (await client.get(f"{API}/admin/movein/config", headers=admin)).json()
    r = await client.put(
        f"{API}/admin/movein/config", json={**cfg, "enabled": False}, headers={**admin, **idem()}
    )
    assert r.status_code == 200 and not r.json()["enabled"]
    assert not (await client.get(f"{API}/movein/info", headers=w.customer)).json()["enabled"]
    r = await post(client, f"{API}/objects/{oid}/movein", w.customer, {"tier": "base"})
    assert r.status_code == 409 and r.json()["type"].endswith("movein-off")

    # Картинки с мебелью без подключённой нейросети не заказать.
    await client.put(f"{API}/admin/movein/config", json=cfg, headers={**admin, **idem()})
    await post(client, f"{API}/objects/{oid}/movein", w.customer, {"tier": "base"})
    r = await post(
        client, f"{API}/objects/{oid}/movein/renders", w.customer, {"room_key": "living"}
    )
    assert r.status_code == 409 and r.json()["type"].endswith("renderer-off")


async def test_offer_after_last_stage(client: AsyncClient, admin: dict[str, str], engine) -> None:  # type: ignore[no-untyped-def]
    await login(client, CUSTOMER, marketing=True)
    w = await build_world(client, admin)
    oid = w.object_id
    sids = []
    for title in ("Стяжка", "Чистовая отделка"):
        r = await post(client, f"{API}/objects/{oid}/stages", w.estimator, {"title": title})
        sids.append(r.json()["id"])
    cfg = C.MoveinConfig()

    async def offer() -> bool:
        async with AsyncSession(engine, expire_on_commit=False) as db:
            obj = await db.get(RepairObject, oid)
            assert obj is not None
            done = await service.offer_after_acceptance(db, obj, cfg)
            await db.commit()
            return done

    async with engine.begin() as conn:
        await conn.execute(
            text("UPDATE stages SET status = 'accepted' WHERE id = :id"), {"id": sids[0]}
        )
    assert not await offer()  # принят не последний этап
    async with engine.begin() as conn:
        await conn.execute(
            text("UPDATE stages SET status = 'paid' WHERE id = :id"), {"id": sids[1]}
        )
    assert await offer()
    assert not await offer()  # предложение — один раз

    r = (await client.get(f"{API}/objects/{oid}/movein", headers=w.customer)).json()
    assert r["offer"] and r["tier"] == "comfort" and len(r["rooms"]) == 5
    async with AsyncSession(engine) as db:
        sms = (
            (await db.execute(select(Notification).where(Notification.template == "movein_offer")))
            .scalars()
            .all()
        )
        assert len(sms) == 1 and f"/objects/{oid}/movein" in sms[0].payload["url"]
        kit = await db.scalar(select(MoveinKit).where(MoveinKit.object_id == oid))
        assert kit is not None and kit.offered_at is not None


async def test_render_brief_uses_kit() -> None:
    from app.models import MoveinItem

    items = [
        MoveinItem(title="Кровать 160×200", qty=1, visible=True, state="proposed"),
        MoveinItem(title="Комплект постельного белья", qty=2, visible=False, state="proposed"),
        MoveinItem(title="Тумба, тел. +7 916 000-00-01", qty=2, visible=True, state="approved"),
    ]
    room = {"key": "bedroom", "name": "Спальня Анны", "type": "bedroom", "area": 14}
    brief = json.loads(service.render_brief(None, room, {}, items))
    assert brief["room_type"] == "bedroom" and "Анны" not in json.dumps(brief, ensure_ascii=False)
    assert brief["furnish"][0] == "Кровать 160×200"
    assert len(brief["furnish"]) == 2 and "[телефон]" in brief["furnish"][1]


async def test_premium_takes_lux_catalog(client: AsyncClient, admin: dict[str, str]) -> None:
    w = await build_world(client, admin)
    r = await post(
        client,
        f"{API}/furniture",
        admin,
        {
            "title": "Диван Milano",
            "category": "sofa",
            "country": "IT",
            "styles": ["minimal"],
            "price": 1_000_000,
            "currency": "EUR",
            "price_rub_kop": 95_000_000,
            "image_url": "https://img.example/sofa.jpg",
        },
    )
    assert r.status_code == 201, r.text
    r = await post(client, f"{API}/objects/{w.object_id}/movein", w.customer, {"tier": "premium"})
    sofa = r.json()["rooms"][0]["items"][0]
    assert sofa["source"] == "lux" and sofa["title"] == "Диван трёхместный: Диван Milano"
    assert sofa["price_kop"] == 95_000_000 and sofa["image_url"].startswith("https://")
    # Кресло другой категории каталога — из шаблона по цене «Премиума».
    chair = r.json()["rooms"][0]["items"][1]
    assert chair["source"] == "template" and chair["price_kop"] == 4_800_000
