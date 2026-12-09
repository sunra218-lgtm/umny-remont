"""Пакеты дизайна (докупка вариантов, картинок, правок), правки через Миру и
«Утвердить дизайн»."""

import json

from httpx import AsyncClient
from sqlalchemy import select

from app.core.db import get_session
from app.models import DesignRender
from app.modules.ai import privacy
from tests.scenario import build_world, post
from tests.test_design import _put, _seed
from tests.test_design_quota import _draw_done, ai  # noqa: F401
from tests.test_field import media_dir  # noqa: F401


async def _prompts(revision: bool) -> list[str]:
    async for db in get_session():
        q = (
            select(DesignRender.prompt)
            .where(
                DesignRender.revision_id.is_not(None)
                if revision
                else DesignRender.revision_id.is_(None)
            )
            .order_by(DesignRender.created_at)
        )
        return list((await db.execute(q)).scalars())
    return []


async def test_packs_revisions_finalize(  # type: ignore[no-untyped-def]
    client: AsyncClient,
    admin: dict[str, str],
    media_dir,  # noqa: F811
    ai: list[dict],  # type: ignore[type-arg]  # noqa: F811
) -> None:
    # Пакеты видны на сайте вместе с лимитами тарифов.
    pub = (await client.get("/api/v1/design/quotas")).json()
    assert [p["key"] for p in pub["packs"]] == ["basic", "extended", "revision"]
    assert pub["packs"][0]["price_rub"] == 4900 and pub["revisions_on"]
    project = next(t for t in pub["tariffs"] if t["code"] == "project")
    assert project["revisions"] == 2

    await _seed()
    w = await build_world(client, admin)
    base = f"/api/v1/objects/{w.object_id}/design"
    q = (await client.get(f"{base}/quota", headers=w.customer)).json()
    assert q["tariff"] == "turnkey" and q["limits"]["revisions"] == 2
    assert q["packs_on"] and len(q["packs"]) == 3 and q["bought"] == []

    p = (await _put(client, base, w.customer, {"style": "japandi", "rooms_count": 2})).json()
    rooms = [x["key"] for x in p["rooms"]]

    # Правка до картинок — нельзя: правят нарисованный вариант.
    r = await post(client, f"{base}/revisions", w.customer, {"text": "Стены светлее"})
    assert r.status_code == 409 and r.json()["type"].endswith("variant-not-drawn")

    r = await post(client, f"{base}/renders", w.customer)
    assert r.status_code == 200, r.text
    await _draw_done()

    # Правка №1: весь вариант. Телефон и имя клиента в нейросеть не уходят.
    r = await post(
        client,
        f"{base}/revisions",
        w.customer,
        {"text": "Стены светлее, пол темнее. Звоните +7 999 123-45-67"},
    )
    assert r.status_code == 201, r.text
    revs = r.json()
    assert len(revs) == 1 and revs[0]["status"] == "queued" and revs[0]["room_key"] is None
    assert "999" not in revs[0]["text"]
    # Пока рисуется — следующую правку не берём.
    r = await post(client, f"{base}/revisions", w.customer, {"text": "Ещё светлее"})
    assert r.status_code == 409 and r.json()["type"].endswith("render-busy")
    await _draw_done()
    revs = (await client.get(f"{base}/revisions", headers=w.customer)).json()
    assert revs[0]["status"] == "done"
    prompts = await _prompts(revision=True)
    assert len(prompts) == len(rooms)
    brief = json.loads(prompts[0])
    assert brief["wishes"] == [revs[0]["text"]]
    assert "Стены светлее" in privacy.prompt_en(brief) and "Пожелания" in privacy.prompt_ru(brief)
    # Картинки правки не тратят картинки — тратят правку.
    q = (await client.get(f"{base}/quota", headers=w.customer)).json()
    assert q["used"]["images"] == len(rooms) and q["used"]["revisions"] == 1
    assert q["left"]["revisions"] == 1

    # Правка №2: одна комната, прежняя правка учитывается.
    r = await post(
        client, f"{base}/revisions", w.customer, {"text": "Убрать ковёр", "room_key": rooms[0]}
    )
    assert r.status_code == 201, r.text
    await _draw_done()
    last = json.loads((await _prompts(revision=True))[-1])
    assert len(last["wishes"]) == 2 and last["wishes"][-1] == "Убрать ковёр"
    # Проект показывает новую картинку комнаты.
    p = (await client.get(base, headers=w.customer)).json()
    assert all(x["status"] == "done" for x in p["renders"])

    # Правки закончились — предлагаем пакет.
    r = await post(client, f"{base}/revisions", w.customer, {"text": "Шторы серые"})
    assert r.status_code == 429 and r.json()["type"].endswith("design-revisions-limit")
    assert "Ещё одна правка" in r.json()["detail"]

    # Пакет покупает только заказчик.
    r = await post(client, f"{base}/packs/revision", w.boss)
    assert r.status_code == 403
    r = await post(client, f"{base}/packs/nope", w.customer)
    assert r.status_code == 404
    charge = (await post(client, f"{base}/packs/revision", w.customer)).json()
    assert charge["amount_minor"] == 990_00 and charge["pay_url"]
    # Повторное нажатие — тот же счёт.
    again = (await post(client, f"{base}/packs/revision", w.customer)).json()
    assert again["id"] == charge["id"]
    # До оплаты к лимитам ничего не прибавилось.
    q = (await client.get(f"{base}/quota", headers=w.customer)).json()
    assert q["limits"]["revisions"] == 2 and q["bought"] == []
    paid = await post(
        client, f"/api/v1/fake-bank/charges/{charge['id']}/pay", w.customer, {"success": True}
    )
    assert paid.json()["status"] == "paid", paid.text
    q = (await client.get(f"{base}/quota", headers=w.customer)).json()
    assert q["limits"]["revisions"] == 3 and q["extra"]["revisions"] == 1
    assert [b["title"] for b in q["bought"]] == ["Ещё одна правка"]
    r = await post(client, f"{base}/revisions", w.customer, {"text": "Шторы серые"})
    assert r.status_code == 201, r.text
    await _draw_done()

    # Обычная перерисовка после правок тоже помнит пожелания к этому варианту.
    p = (await client.get(base, headers=w.customer)).json()
    room = p["rooms"][0]
    slot, mid = next(iter(p["selections"][room["key"]].items()))
    mats = (await client.get("/api/v1/design/materials", headers=w.customer)).json()
    kind = next(m["kind"] for m in mats if m["id"] == mid)
    other = next(m for m in mats if m["kind"] == kind and m["id"] != mid)
    r = await _put(
        client,
        f"{base}/rooms/{room['key']}/{slot}",
        w.customer,
        {"material_id": other["id"]},
    )
    assert r.status_code == 200, r.text
    r = await post(client, f"{base}/renders", w.customer, {"room_key": room["key"]})
    assert r.status_code == 200, r.text
    plain = json.loads((await _prompts(revision=False))[-1])
    assert len(plain["wishes"]) == 3

    # «Утвердить дизайн»: бригада не может, заказчик может.
    await _draw_done()
    r = await post(client, f"{base}/finalize", w.boss)
    assert r.status_code == 403
    r = await post(client, f"{base}/finalize", w.customer)
    assert r.status_code == 200 and r.json()["finalized_at"]
    q = (await client.get(f"{base}/quota", headers=w.customer)).json()
    assert q["finalized_at"]
    # После утверждения отделку и стиль не меняем, правки не берём.
    r = await _put(client, base, w.customer, {"style": "loft"})
    assert r.status_code == 409 and r.json()["type"].endswith("design-final")
    r = await post(client, f"{base}/revisions", w.customer, {"text": "Ещё"})
    assert r.status_code == 409
    # Вернуть на доработку — снова можно.
    r = await post(client, f"{base}/reopen", w.customer)
    assert r.status_code == 200 and r.json()["finalized_at"] is None
    r = await _put(client, base, w.customer, {"style": "loft"})
    assert r.status_code == 200, r.text

    # Выключатели в админке: пакеты и правки.
    adm = (await client.get("/api/v1/admin/design/packs", headers=admin)).json()
    assert adm["packs_on"] and adm["revisions_on"] and len(adm["purchases"]) == 1
    original = [dict(x) for x in adm["packs"]]
    packs = [dict(x) for x in adm["packs"]]
    packs[0]["price_rub"] = 5900
    r = await _put(
        client,
        "/api/v1/admin/design/packs",
        admin,
        {"packs_on": False, "revisions_on": False, "packs": packs},
    )
    assert r.status_code == 200, r.text
    assert r.json()["packs"][0]["price_rub"] == 5900
    r = await post(client, f"{base}/packs/basic", w.customer)
    assert r.status_code == 404
    q = (await client.get(f"{base}/quota", headers=w.customer)).json()
    assert not q["packs_on"] and q["packs"] == [] and not q["revisions_on"]
    # Купленное остаётся.
    assert q["limits"]["revisions"] == 3
    r = await post(client, f"{base}/revisions", w.customer, {"text": "Ещё"})
    assert r.status_code == 409 and r.json()["type"].endswith("revisions-off")
    assert (await client.get("/api/v1/design/quotas")).json()["packs"] == []
    # Включаем обратно (настройка общая для других тестов).
    back = {"packs_on": True, "revisions_on": True, "packs": original}
    await _put(client, "/api/v1/admin/design/packs", admin, back)
