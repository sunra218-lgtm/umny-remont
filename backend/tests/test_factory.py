"""Контент-завод: подключение в админке, ключ с отпечатком, рекламные ролики платформы."""

import hashlib

import httpx
import pytest
from httpx import AsyncClient

from app.core.config import get_settings
from app.core.db import get_session
from app.modules.ai import llm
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
    monkeypatch.setattr(s, "public_base_url", "https://moonra.example")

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
        json={
            "audience": "builders",
            "lang": "ru",
            "idea": "Заказы для бригад",
            "voice": False,
            "orientation": "horizontal",
        },
        headers={**admin, **idem()},
    )
    assert r.status_code == 200, r.text
    assert sent[0]["kind"] == "ad" and sent[0]["audience"] == "builders"
    assert sent[0]["voice"] is False and sent[0]["orientation"] == "horizontal"
    assert sent[0]["brand"]["logo"].endswith("/brand/faza/video-logo.png")
    assert sent[0]["brand"]["end_v"].endswith("/brand/faza/video-end-v.png")
    v = r.json()["videos"][0]
    assert v["status"] == "processing" and v["voice"] is False and v["orientation"] == "horizontal"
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


async def test_ideas_helper(  # type: ignore[no-untyped-def]
    client: AsyncClient, admin: dict[str, str], monkeypatch: pytest.MonkeyPatch
):
    asked: list[tuple[str, str]] = []

    async def fake_complete(ai, system, messages, **kw):  # type: ignore[no-untyped-def]
        asked.append((system, messages[0]["text"]))
        return llm.Reply(
            text='Вот идеи: {"ideas": [{"title": "Деньги ждут приёмки", "hook": "Платите за '
            'сделанное?", "idea": "Показываем резерв и акт."}, {"title": "", "hook": "", '
            '"idea": ""}]}',
            by="yandexgpt",
        )

    monkeypatch.setattr(llm, "complete", fake_complete)
    r = await client.post(
        "/api/v1/admin/factory/ideas",
        json={"audience": "clients", "lang": "en", "draft": "про оплату", "voice": False},
        headers={**admin, **idem()},
    )
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["by"] == "yandexgpt" and len(out["ideas"]) == 1
    assert out["ideas"][0]["title"] == "Деньги ждут приёмки"
    system, ask = asked[0]
    assert "английский" in system and "без голоса" in system and "«про оплату»" in ask

    async def broken(ai, system, messages, **kw):  # type: ignore[no-untyped-def]
        raise llm.LlmError("нет")

    monkeypatch.setattr(llm, "complete", broken)
    r = await client.post(
        "/api/v1/admin/factory/ideas", json={"audience": "partners"}, headers={**admin, **idem()}
    )
    assert r.status_code == 503

    async def junk(ai, system, messages, **kw):  # type: ignore[no-untyped-def]
        return llm.Reply(text="не знаю", by="gigachat")

    monkeypatch.setattr(llm, "complete", junk)
    r = await client.post(
        "/api/v1/admin/factory/ideas", json={"audience": "app"}, headers={**admin, **idem()}
    )
    assert r.status_code == 502


async def test_journey_videos(  # type: ignore[no-untyped-def]
    client: AsyncClient, admin: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Готовые ролики «Путь клиента»: свои кадры с сайта, фиксированная озвучка, выключатель."""
    from pathlib import Path

    s = get_settings()
    monkeypatch.setattr(s, "content_factory_url", None)
    monkeypatch.setattr(s, "content_factory_key", None)
    monkeypatch.setattr(s, "public_base_url", "https://moonra.example")
    await _put(client, admin, {"url": "https://n8n.example/webhook/moonra"})
    sent: list[dict] = []  # type: ignore[type-arg]

    async def fake_order(conn, brief):  # type: ignore[no-untyped-def]
        sent.append(brief)
        return "promo-j"

    monkeypatch.setattr(factory, "order", fake_order)

    r = await client.get("/api/v1/admin/factory/journeys", headers=admin)
    out = r.json()
    assert r.status_code == 200 and out["enabled"] and out["ready"]
    assert [j["id"] for j in out["items"]] == ["J1", "J2", "J3", "J4", "J5"]
    # Все кадры лежат на сайте в обоих форматах.
    public = Path(__file__).resolve().parents[2] / "web" / "public"
    for j in out["items"]:
        assert 6 <= len(j["frames"]) <= 12 and 30 <= j["seconds"] <= 60
        for f in j["frames"]:
            assert (public / f["preview"].lstrip("/")).is_file()
            assert (public / f["preview"].lstrip("/").replace("/v/", "/h/")).is_file()
        assert "лучшая цена" not in j["narration"].lower()

    url = "/api/v1/admin/factory/journeys/J3/order"
    r = await client.post(url, json={"orientation": "horizontal"}, headers={**admin, **idem()})
    assert r.status_code == 200, r.text
    b = sent[0]
    assert b["kind"] == "ad" and b["orientation"] == "horizontal" and b["voice"] is True
    assert b["frames"][0] == {
        "url": "https://moonra.example/promo/put-klienta/j3/h/01.jpg",
        "dur": 5,
    }
    assert b["narration"].startswith("Один и тот же ремонт") and b["title"]
    assert r.json()["videos"][0]["idea"].startswith("Путь клиента J3")
    assert (
        await client.post(
            "/api/v1/admin/factory/journeys/J9/order", json={}, headers={**admin, **idem()}
        )
    ).status_code == 404

    # Выключили — заказать нельзя.
    r = await client.put(
        "/api/v1/admin/factory/journeys/switch", json={"on": False}, headers={**admin, **idem()}
    )
    assert r.json()["enabled"] is False
    r = await client.post(url, json={}, headers={**admin, **idem()})
    assert r.status_code == 409 and len(sent) == 1

    # Без https-адреса сайта завод кадры не заберёт.
    await client.put(
        "/api/v1/admin/factory/journeys/switch", json={"on": True}, headers={**admin, **idem()}
    )
    monkeypatch.setattr(s, "public_base_url", "http://localhost:3000")
    r = await client.post(url, json={}, headers={**admin, **idem()})
    assert r.status_code == 409 and r.json()["type"].endswith("no-public-url")
