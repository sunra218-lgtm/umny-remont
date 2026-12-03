"""Контент-завод: подключение в админке, ключ с отпечатком, рекламные ролики платформы."""

import hashlib

import httpx
import pytest
from httpx import AsyncClient

from app.core.config import get_settings
from app.core.db import get_session
from app.modules.factory import client as factory
from app.modules.factory import jobs
from app.modules.factory import settings as fs
from tests.conftest import idem


async def _put(client: AsyncClient, headers: dict[str, str], body: dict) -> httpx.Response:  # type: ignore[type-arg]
    return await client.put("/api/v1/admin/factory", json=body, headers={**headers, **idem()})


async def test_connect_and_order_promo(  # type: ignore[no-untyped-def]
    client: AsyncClient, admin: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    s = get_settings()
    monkeypatch.setattr(s, "content_factory_url", None)
    monkeypatch.setattr(s, "content_factory_key", None)

    r = await client.get("/api/v1/admin/factory", headers=admin)
    assert r.status_code == 200 and not r.json()["connected"] and r.json()["videos"] == []
    off = await client.post(
        "/api/v1/admin/factory/videos", json={"audience": "clients"}, headers={**admin, **idem()}
    )
    assert off.status_code == 409

    # Сохраняем адрес — платформа сама создаёт ключ и показывает только отпечаток.
    r = await _put(client, admin, {"url": "https://n8n.example/webhook/moonra/"})
    out = r.json()
    assert (
        r.status_code == 200
        and out["connected"]
        and out["url"] == "https://n8n.example/webhook/moonra"
    )
    fp = out["key_fingerprint"]
    assert len(fp) == 64
    async for db in get_session():
        conn = await fs.load(db)
        assert conn and conn.key and hashlib.sha256(conn.key.encode()).hexdigest() == fp
        break
    # Повторное сохранение адреса ключ не меняет, new_key — меняет.
    same = (await _put(client, admin, {"url": "https://n8n.example/webhook/moonra"})).json()
    assert same["key_fingerprint"] == fp
    new = (
        await _put(client, admin, {"url": "https://n8n.example/webhook/moonra", "new_key": True})
    ).json()
    assert new["key_fingerprint"] != fp
    assert "key" not in new and "mf_" not in str(new)

    sent: list[dict] = []  # type: ignore[type-arg]

    async def fake_order(conn, brief):  # type: ignore[no-untyped-def]
        assert conn.key
        sent.append(brief)
        return "promo-1"

    async def fake_status(conn, job_id):  # type: ignore[no-untyped-def]
        return factory.JobState(
            "done", "https://media.example/p.mp4", "Платите за принятое", "Подпись", "#ремонт"
        )

    monkeypatch.setattr(factory, "order", fake_order)
    monkeypatch.setattr(factory, "status", fake_status)
    r = await client.post(
        "/api/v1/admin/factory/videos",
        json={"audience": "builders", "lang": "ru", "idea": "Заказы для бригад"},
        headers={**admin, **idem()},
    )
    assert r.status_code == 200, r.text
    assert sent[0]["kind"] == "ad" and sent[0]["audience"] == "builders"
    v = r.json()["videos"][0]
    assert v["status"] == "processing"
    async for db in get_session():
        assert await jobs.poll_promos(db) == 1
        break
    v = (await client.get("/api/v1/admin/factory", headers=admin)).json()["videos"][0]
    assert v["status"] == "done" and v["video_url"].endswith(".mp4") and v["hashtags"] == "#ремонт"


async def test_factory_admin_only(client: AsyncClient, admin: dict[str, str]) -> None:
    from tests.scenario import build_world

    w = await build_world(client, admin)
    assert (await client.get("/api/v1/admin/factory", headers=w.customer)).status_code == 403


async def test_ping_messages() -> None:
    conn = fs.Conn(url="https://f.example/webhook/moonra", key="k")

    def handler(codes: int, body: dict):  # type: ignore[no-untyped-def,type-arg]
        def h(request: httpx.Request) -> httpx.Response:
            assert request.url.params["id"] == "ping"
            assert request.headers["Authorization"] == "Bearer k"
            return httpx.Response(codes, json=body)

        return httpx.MockTransport(h)

    assert (await factory.ping(conn, handler(200, {"status": "ok"})))[0]
    ok, msg = await factory.ping(conn, handler(401, {}))
    assert not ok and "ключ" in msg
    ok, msg = await factory.ping(conn, handler(404, {}))
    assert not ok and "moonra" in msg
