"""Что входит в тариф по дизайну (варианты, картинки, ролики) и библиотека непринятых
вариантов для наших роликов — только с согласия заказчика."""

import io
import json
import zipfile

import pytest
from httpx import AsyncClient

from app.core.config import get_settings
from app.core.db import get_session
from app.modules.ai import images
from app.modules.design import jobs
from app.modules.factory import client as factory
from tests.scenario import build_world, post
from tests.test_design import _put, _seed
from tests.test_field import media_dir, photo  # noqa: F401


@pytest.fixture
def ai(monkeypatch: pytest.MonkeyPatch) -> list[dict]:  # type: ignore[type-arg]
    s = get_settings()
    monkeypatch.setattr(s, "yandex_api_key", "test-key")
    monkeypatch.setattr(s, "yandex_folder_id", "b1g")
    monkeypatch.setattr(s, "ai_image", "yandexart")
    monkeypatch.setattr(s, "content_factory_url", "https://factory.example")
    monkeypatch.setattr(s, "content_factory_key", "fk")
    monkeypatch.setattr(s, "public_base_url", "https://moonra.example")
    briefs: list[dict] = []  # type: ignore[type-arg]

    async def fake_start(provider: str, stored: str, seed: int, ai: object) -> images.Started:
        return images.Started(provider, op=f"ya:op{seed}")

    async def fake_poll(op: str) -> bytes | None:
        return photo(5)

    async def fake_order(conn, brief: dict) -> str:  # type: ignore[no-untyped-def,type-arg]
        briefs.append(brief)
        return f"job-{len(briefs)}"

    async def fake_status(conn, job_id: str) -> factory.JobState:  # type: ignore[no-untyped-def]
        return factory.JobState("done", f"https://factory.example/v/{job_id}.mp4")

    monkeypatch.setattr(images, "start", fake_start)
    monkeypatch.setattr(images, "poll", fake_poll)
    monkeypatch.setattr(factory, "order", fake_order)
    monkeypatch.setattr(factory, "status", fake_status)
    return briefs


async def _draw_done() -> None:
    async for db in get_session():
        await jobs.process_renders(db)
        await jobs.process_renders(db)
        await jobs.poll_videos(db)


async def test_quota_and_library(  # type: ignore[no-untyped-def]
    client: AsyncClient,
    admin: dict[str, str],
    media_dir,  # noqa: F811
    ai: list[dict],  # type: ignore[type-arg]
) -> None:
    # На сайте видно, что входит в каждый тариф, без входа.
    pub = (await client.get("/api/v1/design/quotas")).json()
    assert pub["on"] is True
    project = next(t for t in pub["tariffs"] if t["code"] == "project")
    assert (project["variants"], project["images"], project["videos"]) == (3, 30, 2)

    # Администратор задаёт лимиты для «Под ключ» поменьше, чтобы проверить их.
    cfg = (await client.get("/api/v1/admin/design/quota", headers=admin)).json()
    assert cfg["on"] and cfg["library_on"]
    r = await _put(
        client,
        "/api/v1/admin/design/quota",
        admin,
        {
            "on": True,
            "library_on": True,
            "tariffs": {"turnkey": {"variants": 2, "images": 6, "videos": 1}},
        },
    )
    assert r.status_code == 200, r.text
    assert (await client.get("/api/v1/design/quotas")).json()["tariffs"][0]["code"] == "control"

    await _seed()
    w = await build_world(client, admin)
    base = f"/api/v1/objects/{w.object_id}/design"
    q = (await client.get(f"{base}/quota", headers=w.customer)).json()
    assert q["tariff"] == "turnkey" and q["limits"] == {
        "variants": 2,
        "images": 6,
        "videos": 1,
        "revisions": 2,
    }
    assert q["used"]["images"] == 0 and q["can_consent"] and not q["consent"]
    # Бригада видит лимиты, но согласие не даёт.
    q_boss = (await client.get(f"{base}/quota", headers=w.boss)).json()
    assert not q_boss["can_consent"]

    p = (await _put(client, base, w.customer, {"style": "japandi", "rooms_count": 2})).json()
    rooms = [x["key"] for x in p["rooms"]]
    assert 3 <= len(rooms) <= 5
    # Все комнаты сразу — в лимит 6 картинок помещается.
    r = await post(client, f"{base}/renders", w.customer)
    assert r.status_code == 200, r.text
    await _draw_done()
    q = (await client.get(f"{base}/quota", headers=w.customer)).json()
    assert q["used"]["variants"] == 1 and q["used"]["images"] == len(rooms)
    assert q["used"]["styles"] == ["japandi"]

    # Второй стиль: нового варианта хватает, а картинок — нет на все комнаты.
    await _put(client, base, w.customer, {"style": "loft"})
    left = 6 - len(rooms)
    r = await post(client, f"{base}/renders", w.customer)
    assert r.status_code == 429 and r.json()["type"].endswith("design-images-limit")
    assert f"осталось {left}" in r.json()["detail"]
    if left:
        r = await post(client, f"{base}/renders", w.customer, {"room_key": rooms[0]})
        assert r.status_code == 200, r.text
        await _draw_done()
    # Третий стиль — варианты по тарифу закончились.
    await _put(client, base, w.customer, {"style": "neoclassic"})
    r = await post(client, f"{base}/renders", w.customer, {"room_key": rooms[0]})
    assert r.status_code == 429
    assert r.json()["type"].rsplit("/", 1)[1] in ("design-variants-limit", "design-images-limit")
    # Администратор может дорисовать сверх тарифа (считается в использованное).
    r = await post(client, f"{base}/renders", admin, {"room_key": rooms[0]})
    assert r.status_code == 200, r.text
    await _draw_done()

    # Ролик: один по тарифу.
    r = await post(client, f"{base}/video", w.customer)
    assert r.status_code == 200, r.text
    await _draw_done()
    r = await post(client, f"{base}/video", w.customer)
    assert r.status_code == 429 and r.json()["type"].endswith("design-videos-limit")
    q = (await client.get(f"{base}/quota", headers=w.customer)).json()
    assert q["used"]["videos"] == 1 and q["left"]["videos"] == 0

    # Без согласия в библиотеку ничего не попадает.
    lib = (await client.get("/api/v1/admin/content", headers=admin)).json()
    assert lib["items"] == [] and lib["library_on"]

    # Заказчик даёт согласие — непринятые варианты (прежние стили) уходят в библиотеку.
    q = (await _put(client, f"{base}/content-consent", w.customer, {"agree": True})).json()
    assert q["consent"] is True
    me = (await client.get("/api/v1/me", headers=w.customer)).json()
    c = next(x for x in me["consents"] if x["type"] == "design_content")
    assert c["text_version"] == "2026-12-v1"
    # Ролик последней версии клиент не менял — он «принят», его не берём. Меняем стиль.
    await _put(client, base, w.customer, {"style": "scandi"})
    lib = (await client.get("/api/v1/admin/content", headers=admin)).json()
    kinds = [i["kind"] for i in lib["items"]]
    assert lib["added"] == len(kinds) and kinds.count("video") == 1
    assert kinds.count("image") >= len(rooms) + 1
    assert all(i["status"] == "new" for i in lib["items"])
    img = [i for i in lib["items"] if i["kind"] == "image"]
    assert {i["style"] for i in img} >= {"japandi", "neoclassic"}
    assert all(i["room_type"] for i in img)
    # Только обезличенное: в ответе нет ни адреса, ни названий комнат, ни id объекта.
    raw = json.dumps(lib, ensure_ascii=False)
    assert "object_id" not in raw and "address" not in raw
    assert (await client.get(img[0]["url"])).status_code == 200
    # Повторный сбор ничего не дублирует.
    assert (await client.get("/api/v1/admin/content", headers=admin)).json()["added"] == 0

    # Отмечаем: две картинки подходят, одна — убрать.
    ok_ids = [img[0]["id"], img[1]["id"]]
    r = await _put(client, "/api/v1/admin/content", admin, {"ids": ok_ids, "status": "ok"})
    assert r.json()["counts"]["ok"] == 2
    r = await _put(
        client, "/api/v1/admin/content", admin, {"ids": [img[2]["id"]], "status": "excluded"}
    )
    assert r.json()["counts"]["excluded"] == 1

    # ZIP: только отмеченные «Подходит», с manifest.json без данных клиента.
    r = await client.get("/api/v1/admin/content/export", headers=admin)
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    z = zipfile.ZipFile(io.BytesIO(r.content))
    names = z.namelist()
    assert "manifest.json" in names and len([n for n in names if n.endswith(".jpg")]) == 2
    manifest = json.loads(z.read("manifest.json"))
    assert {"style", "room_type"} <= set(manifest["items"][0])
    lib = (await client.get("/api/v1/admin/content?status=used", headers=admin)).json()
    assert len(lib["items"]) == 2 and lib["items"][0]["used_in"].startswith("zip")

    # В контент-завод — тем же форматом, что ролик по дизайну (kind=design), до 4 кадров.
    r = await post(client, "/api/v1/admin/content/factory", admin, {"ids": [img[3]["id"]]})
    assert r.status_code == 422  # ещё не отмечена «Подходит»
    await _put(client, "/api/v1/admin/content", admin, {"ids": [img[3]["id"]], "status": "ok"})
    r = await post(
        client, "/api/v1/admin/content/factory", admin, {"ids": [img[3]["id"]], "idea": "Тест"}
    )
    assert r.status_code == 200, r.text
    brief = ai[-1]
    assert brief["kind"] == "design" and brief["project_id"] == "library"
    assert brief["images"][0]["url"].startswith("https://moonra.example/api/v1/files/content/")
    assert "+7" not in json.dumps(brief)
    factory_tab = (await client.get("/api/v1/admin/factory", headers=admin)).json()
    assert any("библиотеки" in (v.get("idea") or "") for v in factory_tab["videos"])

    # Отзыв согласия: всё неиспользованное убираем, ссылки перестают открываться.
    new_item = img[4]
    q = (await _put(client, f"{base}/content-consent", w.customer, {"agree": False})).json()
    assert q["consent"] is False
    lib = (await client.get("/api/v1/admin/content", headers=admin)).json()
    assert lib["counts"]["new"] == 0 and lib["counts"]["ok"] == 0
    assert lib["counts"]["withdrawn"] >= 1 and lib["counts"]["used"] == 3
    assert (await client.get(new_item["url"])).status_code == 404

    # Бригада согласие дать не может; выключенные лимиты не мешают рисовать.
    r = await _put(client, f"{base}/content-consent", w.boss, {"agree": True})
    assert r.status_code == 403
    await _put(
        client,
        "/api/v1/admin/design/quota",
        admin,
        {"on": False, "library_on": False, "tariffs": {}},
    )
    r = await post(client, f"{base}/renders", w.customer, {"room_key": rooms[0]})
    assert r.status_code == 200, r.text


async def test_quota_requires_admin(client: AsyncClient, admin: dict[str, str]) -> None:
    w = await build_world(client, admin)
    assert (await client.get("/api/v1/admin/content", headers=w.customer)).status_code == 403
    assert (await client.get("/api/v1/admin/design/quota", headers=w.customer)).status_code == 403
    bad = await _put(
        client,
        "/api/v1/admin/design/quota",
        admin,
        {
            "on": True,
            "library_on": True,
            "tariffs": {"nope": {"variants": 1, "images": 1, "videos": 0}},
        },
    )
    assert bad.status_code == 422
