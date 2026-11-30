"""Маркетплейс 2: категории исполнителей, портфолио работами, заказы разных категорий,
дизайнер по отклику, замена подрядчика на идущем ремонте."""

from httpx import AsyncClient
from sqlalchemy import text

from tests.conftest import idem, login
from tests.scenario import build_world, fund_stage, post
from tests.test_field import media_dir, photo  # noqa: F401
from tests.test_market import _org, _put

ARCH_BOSS = "+79160000021"
BRIGADE_BOSS = "+79160000022"
DESIGNER = "+79160000023"
NEW_BOSS = "+79160000024"


async def _designer(client: AsyncClient, admin: dict[str, str]):  # type: ignore[no-untyped-def]
    d = await login(client, DESIGNER)
    d_id = (await client.get("/api/v1/me", headers=d)).json()["id"]
    prof = {"display_name": "Анна Светлова", "city": "Москва", "styles": ["scandi"]}
    assert (await _put(client, "/api/v1/designers/me", d, prof)).status_code == 200
    await _put(client, f"/api/v1/designers/{d_id}/verify", admin, {"verified": True})
    return d, d_id


async def test_categories_portfolio_and_orders(  # type: ignore[no-untyped-def]
    client: AsyncClient,
    admin: dict[str, str],
    engine,
    media_dir,  # noqa: F811
) -> None:
    w = await build_world(client, admin, contractor=False)
    arch_id, arch = await _org(client, admin, "7728168971", "ООО «Бюро Линия»", ARCH_BOSS, True)
    brig_id, brig = await _org(client, admin, "7736050003", "ИП Сидоров", BRIGADE_BOSS, True)
    designer, designer_id = await _designer(client, admin)

    # Профили: архитектор и бригада, у бригады смежные работы.
    prof = f"/api/v1/contractors/{arch_id}/profile"
    body = {"kind": "architect", "display_name": "Бюро «Линия»", "city": "Москва"}
    assert (await _put(client, prof, arch, body)).json()["kind"] == "architect"
    assert (await _put(client, prof, arch, {**body, "kind": "wizard"})).status_code == 422
    body = {
        "kind": "brigade",
        "display_name": "Бригада Сидорова",
        "specializations": ["tiling", "smart_home"],
    }
    assert (
        await _put(client, f"/api/v1/contractors/{brig_id}/profile", brig, body)
    ).status_code == 200

    # Портфолио работами: работа с цифрами и фото к ней.
    works = f"/api/v1/contractors/{brig_id}/works"
    work = {
        "title": "Санузел под ключ",
        "area_m2": 4.5,
        "days": 12,
        "budget_kop": 35_000_000,
        "year": 2025,
        "work_types": ["tiling"],
    }
    assert (await post(client, works, w.customer, work)).status_code == 403
    assert (await post(client, works, brig, {**work, "work_types": ["magic"]})).status_code == 422
    # Чужой объект нельзя выдать за свою работу на платформе.
    assert (await post(client, works, brig, {**work, "object_id": w.object_id})).status_code == 422
    c = (await post(client, works, brig, work)).json()
    wk = c["works"][0]
    assert wk["title"] == "Санузел под ключ" and wk["area_m2"] == 4.5 and not wk["on_platform"]
    r = await client.post(
        f"/api/v1/contractors/{brig_id}/portfolio",
        files={"photo": ("p.jpg", photo(3), "image/jpeg")},
        data={"caption": "После", "work_id": wk["id"]},
        headers={**brig, **idem()},
    )
    assert r.status_code == 201, r.text
    c = r.json()
    assert c["portfolio"] == [] and c["works"][0]["photos"][0]["caption"] == "После"
    assert c["works_count"] == 1
    edited = await client.put(
        f"{works}/{wk['id']}", json={**work, "days": 10}, headers={**brig, **idem()}
    )
    assert edited.json()["works"][0]["days"] == 10

    # Общий каталог: все категории, фильтр по категории и виду работ.
    allx = (await client.get("/api/v1/market/specialists", headers=w.customer)).json()
    cats = {x["name"]: x["category"] for x in allx}
    assert cats == {
        "ООО «Ремонт»": "company",
        "Бюро «Линия»": "architect",
        "Бригада Сидорова": "brigade",
        "Анна Светлова": "designer",
    }
    assert [x["id"] for x in allx if x["category"] == "designer"] == [designer_id]
    only = (
        await client.get("/api/v1/market/specialists?category=architect", headers=w.customer)
    ).json()
    assert [x["id"] for x in only] == [arch_id]
    smart = (
        await client.get("/api/v1/market/specialists?work_type=smart_home", headers=w.customer)
    ).json()
    assert [x["name"] for x in smart] == ["Бригада Сидорова"] and "Умный дом" in smart[0]["tags"]

    # Заказ на архитектурный проект — без выбора режима «сам/платформа».
    obj = f"/api/v1/objects/{w.object_id}"
    order = {
        "category": "architecture",
        "title": "Перепланировка двушки",
        "area_hint": "Москва, САО",
        "budget_kop": 15_000_000,
    }
    assert (await post(client, f"{obj}/market-orders", w.stranger, order)).status_code == 404
    t = (await post(client, f"{obj}/market-orders", w.customer, order)).json()
    assert t["category"] == "architecture" and t["status"] == "open"
    assert (await post(client, f"{obj}/market-orders", w.customer, order)).status_code == 409
    async with engine.begin() as conn:
        to = (
            (
                await conn.execute(
                    text(
                        "SELECT u.phone FROM notifications n JOIN users u ON u.id = n.user_id "
                        "WHERE n.template = 'market_task'"
                    )
                )
            )
            .scalars()
            .all()
        )
    assert to == [ARCH_BOSS]

    # Видят заказ только те, кто такие берёт; бригада откликнуться не может.
    seen = (await client.get("/api/v1/market/tasks", headers=arch)).json()
    assert [x["id"] for x in seen] == [t["id"]] and "Новая" not in str(seen)
    assert (await client.get("/api/v1/market/tasks", headers=brig)).json() == []
    bids = f"/api/v1/market-tasks/{t['id']}/bids"
    no = await post(client, bids, brig, {"price_kop": 1_000_000, "days": 10})
    assert no.status_code == 403 and no.json()["type"] == "/problems/wrong-category"
    mine = (await post(client, bids, arch, {"price_kop": 12_000_000, "days": 20})).json()
    assert mine["my_bid"]["price_kop"] == 12_000_000

    # Заказчик выбирает — обмен контактами; подрядчик объекта не назначается.
    view = (await client.get(f"{obj}/market-orders", headers=w.customer)).json()
    arch_bid = view[0]["bids"][0]
    assert arch_bid["contractor"]["kind"] == "architect"
    won = (await post(client, f"/api/v1/market-bids/{arch_bid['id']}/accept", w.customer)).json()
    assert won["status"] == "awarded" and won["executor_phone"] == ARCH_BOSS
    assert won["executor_name"] == "Бюро «Линия»"
    o = (await client.get(obj, headers=w.customer)).json()
    assert o["contractor_org_id"] is None
    assert (await client.get(obj, headers=arch)).status_code == 404
    got = (await client.get("/api/v1/market/my-orders", headers=arch)).json()
    assert got[0]["address"].startswith("Москва, ул. Новая") and got[0]["customer_phone"]

    # Сдал работу — заказчик отмечает и оценивает исполнителя.
    review = {"rating": 5, "text": "Быстро и толково", "org_id": arch_id}
    assert (await post(client, f"{obj}/contractor-review", w.customer, review)).status_code == 409
    done = (await post(client, f"/api/v1/market-tasks/{t['id']}/done", w.customer)).json()
    assert done["status"] == "done"
    r = await post(client, f"{obj}/contractor-review", w.customer, review)
    assert r.status_code == 201 and r.json()["org_id"] == arch_id
    card = (await client.get(f"/api/v1/contractors/{arch_id}", headers=w.customer)).json()
    assert card["rating"] == 5.0 and card["reviews"] == 1
    # Ремонт и дизайн так не сдаются — у них свой путь.
    repair = (await _put(client, f"{obj}/match-mode", w.customer, {"mode": "market"})).json()
    assert repair == {"mode": "market"}

    # Дизайн-проект по откликам: нужен выбранный стиль, откликаются дизайнеры.
    design = {"category": "design", "title": "Дизайн-проект квартиры", "area_hint": "Москва, САО"}
    assert (await post(client, f"{obj}/market-orders", w.customer, design)).status_code == 409
    from tests.test_design import _seed as seed_design

    await seed_design()
    await _put(client, f"{obj}/design", w.customer, {"style": "scandi"})
    d = (await post(client, f"{obj}/market-orders", w.customer, design)).json()
    assert (await client.get("/api/v1/market/tasks", headers=designer)).json()[0]["id"] == d["id"]
    dbids = f"/api/v1/market-tasks/{d['id']}/bids"
    assert (await post(client, dbids, arch, {"price_kop": 1, "days": 1})).status_code == 403
    dv = (await post(client, dbids, designer, {"price_kop": 9_000_000, "days": 30})).json()
    assert dv["my_bid"]["designer_id"] == designer_id
    view = (await client.get(f"{obj}/market-orders", headers=w.customer)).json()
    dbid = next(x for x in view if x["category"] == "design")["bids"][0]
    assert dbid["designer"]["name"] == "Анна Светлова"
    await post(client, f"/api/v1/market-bids/{dbid['id']}/accept", w.customer)
    soul = (await client.get(f"{obj}/soul", headers=w.customer)).json()
    # Выбор дизайнера = резерв его оплаты в безопасной сделке; работа — после оплаты.
    assert soul["soul"] and soul["contract"]["status"] == "funding"
    assert soul["contract"]["fee_kop"] == 9_000_000
    assert (await client.get(f"{obj}/design", headers=designer)).status_code == 404
    pid = soul["contract"]["payment"]["id"]
    await post(client, f"/api/v1/fake-bank/payments/{pid}/pay", w.customer, {})
    soul = (await client.get(f"{obj}/soul", headers=w.customer)).json()
    assert soul["contract"]["status"] == "working"
    assert (await client.get(f"{obj}/design", headers=designer)).status_code == 200
    no_done = await post(client, f"/api/v1/market-tasks/{d['id']}/done", w.customer)
    assert no_done.status_code == 409


async def test_replace_contractor(  # type: ignore[no-untyped-def]
    client: AsyncClient,
    admin: dict[str, str],
    engine,
) -> None:
    w = await build_world(client, admin)
    new_id, new = await _org(client, admin, "7728168971", "ООО «Новый мастер»", NEW_BOSS, True)
    obj = f"/api/v1/objects/{w.object_id}"
    stages = []
    for title in ("Демонтаж", "Электрика", "Плитка"):
        r = await post(client, f"{obj}/stages", w.estimator, {"title": title})
        stages.append(r.json()["id"])
    await post(
        client, f"{obj}/assignments", w.boss, {"user_id": w.user_ids["foreman"], "role": "foreman"}
    )
    # Первый этап принят и оплачен, второй в работе, третий не начат.
    await fund_stage(client, engine, w, stages[1])
    async with engine.begin() as conn:
        await conn.execute(text("UPDATE stages SET status='paid' WHERE id=:id"), {"id": stages[0]})
        await conn.execute(
            text("UPDATE stages SET status='in_progress', progress_pct=60 WHERE id=:id"),
            {"id": stages[1]},
        )
    o = (await client.get(obj, headers=w.customer)).json()
    assert o["status"] == "active"

    url = f"{obj}/contractor/replace"
    why = {"reason": "Срывают сроки, на объекте никого нет", "mode": "market"}
    assert (await post(client, url, w.boss, why)).status_code == 403
    assert (await post(client, url, w.customer, {**why, "reason": "плохо"})).status_code == 422
    # Посреди выплаты — нельзя: деньги должны уйти тому, кто сделал работу.
    async with engine.begin() as conn:
        await conn.execute(
            text("UPDATE stages SET status='accepted' WHERE id=:id"), {"id": stages[2]}
        )
    r = await post(client, url, w.customer, why)
    assert r.status_code == 409 and r.json()["type"] == "/problems/payout-pending"
    async with engine.begin() as conn:
        await conn.execute(
            text("UPDATE stages SET status='planned' WHERE id=:id"), {"id": stages[2]}
        )

    ch = await post(client, url, w.customer, why)
    assert ch.status_code == 201, ch.text
    ch = ch.json()
    assert ch["old_org_id"] == w.org_id and ch["new_org_id"] is None
    assert [s["title"] for s in ch["stages_reset"]] == ["Электрика"]
    st = {
        s["title"]: s["status"]
        for s in (await client.get(f"{obj}/stages", headers=w.customer)).json()
    }
    assert st == {"Демонтаж": "paid", "Электрика": "ready", "Плитка": "planned"}
    # Прежний подрядчик и его прораб больше не видят объект; ему пришло СМС.
    assert (await client.get(obj, headers=w.boss)).status_code == 404
    assert (await client.get(obj, headers=w.foreman)).status_code == 404
    async with engine.begin() as conn:
        n = await conn.scalar(
            text("SELECT count(*) FROM notifications WHERE template='contractor_replaced'")
        )
    assert n == 1
    assert (await post(client, url, w.customer, why)).status_code == 409

    # Нового выбирают по откликам на идущем ремонте.
    task = {"title": "Доделать ремонт: электрика и плитка", "area_hint": "Москва, СВАО"}
    t = (await _put(client, f"{obj}/market-task", w.customer, task)).json()
    assert t["status"] == "open"
    b = (
        await post(
            client,
            f"/api/v1/market-tasks/{t['id']}/bids",
            new,
            {"price_kop": 30_000_000, "days": 40},
        )
    ).json()
    assert b["my_bid"]
    # Прежний подрядчик на этот объект больше не откликается… но формально может — заказчик решает.
    view = (await client.get(f"{obj}/market-task", headers=w.customer)).json()
    bid_id = view["bids"][0]["id"]
    won = await post(client, f"/api/v1/market-bids/{bid_id}/accept", w.customer)
    assert won.status_code == 200, won.text
    o = (await client.get(obj, headers=w.customer)).json()
    assert o["contractor_org_id"] == new_id and o["status"] == "active"
    assert (await client.get(obj, headers=new)).status_code == 200
    hist = (await client.get(f"{obj}/contractor-changes", headers=w.customer)).json()
    assert hist[0]["new_org_id"] == new_id and hist[0]["replaced_at"]
    assert hist[0]["new_name"] == "ООО «Новый мастер»"

    # Прежнего подрядчика можно оценить сразу, нового — после завершения.
    r = await post(
        client, f"{obj}/contractor-review", w.customer, {"rating": 2, "org_id": w.org_id}
    )
    assert r.status_code == 201
    assert (
        await post(client, f"{obj}/contractor-review", w.customer, {"rating": 5})
    ).status_code == 409
    mine = (
        await client.get(f"{obj}/contractor-review?org_id={w.org_id}", headers=w.customer)
    ).json()
    assert mine["rating"] == 2


async def test_admin_assigns_after_replace(  # type: ignore[no-untyped-def]
    client: AsyncClient,
    admin: dict[str, str],
    engine,
) -> None:
    w = await build_world(client, admin)
    new_id, _ = await _org(client, admin, "7728168971", "ООО «Новый мастер»", NEW_BOSS, True)
    obj = f"/api/v1/objects/{w.object_id}"
    async with engine.begin() as conn:
        await conn.execute(
            text("UPDATE objects SET status='active' WHERE id=:id"), {"id": w.object_id}
        )
    put = f"{obj}/contractor"
    # На идущем ремонте администратор не меняет подрядчика в обход замены.
    r = await client.put(put, json={"contractor_org_id": new_id}, headers={**admin, **idem()})
    assert r.status_code == 409
    why = {"reason": "Не выходят на связь неделю", "mode": "platform"}
    assert (await post(client, f"{obj}/contractor/replace", w.customer, why)).status_code == 201
    async with engine.begin() as conn:
        n = await conn.scalar(
            text("SELECT count(*) FROM notifications WHERE template='contractor_needed'")
        )
    assert n == 1
    r = await client.put(put, json={"contractor_org_id": new_id}, headers={**admin, **idem()})
    assert r.status_code == 200, r.text
    hist = (await client.get(f"{obj}/contractor-changes", headers=w.customer)).json()
    assert hist[0]["new_org_id"] == new_id and hist[0]["mode"] == "platform"
