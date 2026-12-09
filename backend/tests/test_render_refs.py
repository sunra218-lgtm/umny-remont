"""Картинки комнат по фото выбранных товаров (образцы для нейросети) и запасной путь по тексту."""

import base64
import io
import json

import httpx
import pytest
from httpx import AsyncClient
from PIL import Image
from sqlalchemy import select, update

from app.core.config import get_settings
from app.core.db import get_session
from app.models import DesignMaterial, DesignRender
from app.modules.ai import images, privacy
from app.modules.ai import settings as ai
from app.modules.design import jobs, service
from tests.conftest import idem
from tests.scenario import build_world, post
from tests.test_field import media_dir  # noqa: F401


def _ai(**kw: object) -> ai.AiSettings:
    return ai.AiSettings(**{**ai.defaults().model_dump(), **kw})


def _png() -> bytes:
    out = io.BytesIO()
    Image.new("RGB", (2000, 1200), (180, 140, 90)).save(out, "PNG")
    return out.getvalue()


BRIEF = {
    "type": "living",
    "area_m2": 18,
    "finishes": {
        "floor": {
            "title": "Ламинат дуб",
            "color": "#B08850",
            "pattern": "plank",
            "image": "https://shop.example/floor.png",
        },
        "walls": {
            "title": "Краска белая",
            "color": "#FFFFFF",
            "pattern": "paint",
            "image": "https://shop.example/can.png",
        },
        "door": {
            "title": "Дверь",
            "color": "#EEEEEE",
            "pattern": None,
            "image": "http://shop.example/door.png",
        },
        "ceiling": {
            "title": "Натяжной",
            "color": "#FFFFFF",
            "pattern": None,
            "image": "https://shop.example/ceil.png",
        },
        "light": {
            "title": "Светильник",
            "color": "#000000",
            "pattern": None,
            "image": "https://shop.example/l.png",
        },
    },
}


def test_brief_refs() -> None:
    assert "refs" not in privacy.brief_for_ai("loft", BRIEF)
    b = privacy.brief_for_ai("loft", BRIEF, set(BRIEF["finishes"]))
    # Краска (на фото банка), не-https и свет — без фото; порядок по важности.
    assert b["refs"] == [
        {"slot": "floor", "url": "https://shop.example/floor.png"},
        {"slot": "ceiling", "url": "https://shop.example/ceil.png"},
    ]
    assert privacy.brief_for_ai("loft", BRIEF, {"ceiling"})["refs"][0]["slot"] == "ceiling"
    assert "image" not in json.dumps(b["finishes"])
    note = privacy.refs_note(b, ["floor"])
    assert "photo 1 = floor (Ламинат дуб)" in note


STORED = json.dumps(privacy.brief_for_ai("loft", BRIEF, set(BRIEF["finishes"])), ensure_ascii=False)


@pytest.fixture
def tunnel(monkeypatch: pytest.MonkeyPatch) -> None:
    s = get_settings()
    monkeypatch.setattr(s, "openai_api_key", "sk")
    monkeypatch.setattr(s, "openai_base_url", "https://tunnel.example/v1")

    async def public(host: str) -> bool:
        return host != "10.0.0.1"

    monkeypatch.setattr(images, "_is_public", public)


def _handler(seen: list[str], edits_status: int = 200):  # type: ignore[no-untyped-def]
    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.path)
        if request.url.host == "shop.example":
            if request.url.path == "/ceil.png":
                return httpx.Response(404)
            return httpx.Response(200, content=_png(), headers={"content-type": "image/png"})
        if request.url.path == "/v1/images/edits":
            body = request.content.decode("latin-1")
            assert 'name="image[]"' in body and "photo 1 = floor" in body
            assert body.count('name="image[]"') == 1  # фото потолка не скачалось
            if edits_status != 200:
                return httpx.Response(edits_status, json={"error": {"message": "no edits"}})
            return httpx.Response(
                200, json={"data": [{"b64_json": base64.b64encode(b"ref").decode()}]}
            )
        if request.url.path == "/v1/images/generations":
            assert "Attached" not in json.loads(request.content)["prompt"]
            return httpx.Response(
                200, json={"data": [{"b64_json": base64.b64encode(b"txt").decode()}]}
            )
        return httpx.Response(404)

    return handler


async def test_openai_with_refs(tunnel: None) -> None:
    seen: list[str] = []
    t = httpx.MockTransport(_handler(seen))
    got = await images.start("openai", STORED, 1, _ai(), transport=t)
    assert got.image == b"ref" and got.by_photo
    assert "/v1/images/generations" not in seen

    # Туннель не умеет /images/edits — рисуем по тексту.
    seen.clear()
    t = httpx.MockTransport(_handler(seen, edits_status=404))
    got = await images.start("openai", STORED, 1, _ai(), transport=t)
    assert got.image == b"txt" and not got.by_photo
    assert seen[-1] == "/v1/images/generations"

    # Выключено в админке — фото не качаем вовсе.
    seen.clear()
    got = await images.start("openai", STORED, 1, _ai(photo_refs="off"), transport=t)
    assert got.image == b"txt" and seen == ["/v1/images/generations"]


async def test_ref_fetch_guards(tunnel: None) -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        if request.url.path == "/big.png":
            return httpx.Response(200, content=b"x" * (images.REF_MAX_BYTES + 10))
        return httpx.Response(200, content=b"<html>", headers={"content-type": "text/html"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as c:
        assert await images._fetch_ref(c, "https://10.0.0.1/a.png") is None
        assert await images._fetch_ref(c, "http://shop.example/a.png") is None
        assert await images._fetch_ref(c, "https://shop.example/big.png") is None
        assert await images._fetch_ref(c, "https://shop.example/page") is None
    assert all("10.0.0.1" not in u for u in calls)


async def test_private_hosts_blocked() -> None:
    assert not await images._is_public("127.0.0.1")
    assert not await images._is_public("192.168.1.10")
    assert await images._is_public("8.8.8.8")


async def test_order_renders_with_refs(  # type: ignore[no-untyped-def]
    client: AsyncClient,
    admin: dict[str, str],
    tunnel: None,
    media_dir,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async for db in get_session():
        await service.seed_materials(db)
        await db.execute(update(DesignMaterial).values(image_url="https://shop.example/p.png"))
        await db.commit()
    w = await build_world(client, admin)
    base = f"/api/v1/objects/{w.object_id}/design"
    p = (await client.put(base, json={"style": "loft"}, headers={**w.customer, **idem()})).json()
    room = p["rooms"][0]["key"]

    async def stored() -> dict:
        async for db in get_session():
            r = (
                (
                    await db.execute(
                        select(DesignRender)
                        .where(DesignRender.room_key == room)
                        .order_by(DesignRender.created_at.desc())
                    )
                )
                .scalars()
                .first()
            )
            assert r is not None
            return json.loads(r.prompt)
        raise AssertionError

    # По умолчанию — фото всех выбранных товаров.
    assert (
        await post(client, f"{base}/renders", w.customer, {"room_key": room})
    ).status_code == 200
    first = await stored()
    assert first["refs"] and all(r["url"] == "https://shop.example/p.png" for r in first["refs"])

    # Нарисовано по фото — заказчик видит отметку.
    async def fake_start(provider, stored, seed, a):  # type: ignore[no-untyped-def]
        assert json.loads(stored)["refs"]
        return images.Started(provider, image=_png(), by_photo=True)

    monkeypatch.setattr(images, "start", fake_start)
    async for db in get_session():
        assert await jobs.process_renders(db) == 1
    p = (await client.get(base, headers=w.customer)).json()
    assert [x["by_photo"] for x in p["renders"] if x["room_key"] == room] == [True]

    # «Только утверждённые»: пока ничего не утверждено — без фото.
    a = (await client.get("/api/v1/admin/ai", headers=admin)).json()["settings"]
    r = await client.put(
        "/api/v1/admin/ai", json={**a, "photo_refs": "approved"}, headers={**admin, **idem()}
    )
    assert r.status_code == 200, r.text
    async for db in get_session():
        await db.execute(update(DesignRender).values(status="failed"))
        await db.commit()
    await post(client, f"{base}/renders", w.customer, {"room_key": room})
    assert "refs" not in await stored()


def test_view_prompts() -> None:
    b = privacy.brief_for_ai("loft", BRIEF, None, "window")
    assert b["view"] == "window" and "window side" in privacy.prompt_en(b)
    assert "от окна" in privacy.prompt_ru(b)
    main = privacy.brief_for_ai("loft", BRIEF)
    assert "view" not in main and "eye-level wide-angle shot," in privacy.prompt_en(main)


async def test_view_from_main_image(tunnel: None) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/images/edits"
        body = request.content.decode("latin-1")
        assert body.count('name="image[]"') == 1 and "same room already designed" in body
        return httpx.Response(200, json={"data": [{"b64_json": base64.b64encode(b"v").decode()}]})

    stored = json.dumps(privacy.brief_for_ai("loft", BRIEF, None, "door"))
    t = httpx.MockTransport(handler)
    got = await images.start("openai", stored, 1, _ai(), transport=t, base=_png())
    # Образец — общий вид, а не фото товаров: подпись «по фото товаров» не ставим.
    assert got.image == b"v" and not got.by_photo


async def test_order_extra_views(  # type: ignore[no-untyped-def]
    client: AsyncClient,
    admin: dict[str, str],
    tunnel: None,
    media_dir,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async for db in get_session():
        await service.seed_materials(db)
    w = await build_world(client, admin)
    base = f"/api/v1/objects/{w.object_id}/design"
    p = (await client.put(base, json={"style": "loft"}, headers={**w.customer, **idem()})).json()
    room = p["rooms"][0]["key"]
    info = (await client.get("/api/v1/design/info", headers=w.customer)).json()
    assert info["extra_views"] and info["views"]["window"] == "От окна"

    seen: list[bytes | None] = []

    async def fake_start(provider, stored, seed, a, base=None):  # type: ignore[no-untyped-def]
        seen.append(base)
        return images.Started(provider, image=_png())

    monkeypatch.setattr(images, "start", fake_start)

    async def order(body: dict) -> httpx.Response:
        return await post(client, f"{base}/renders", w.customer, body)

    assert (await order({"view": "window"})).status_code == 422  # без комнаты
    assert (await order({"room_key": room, "view": "window"})).status_code == 409  # нет общего вида
    assert (await order({"room_key": room})).status_code == 200
    async for db in get_session():
        await jobs.process_renders(db)
    r = await order({"room_key": room, "view": "window"})
    assert r.status_code == 200, r.text
    async for db in get_session():
        await jobs.process_renders(db)
        stored = (
            await db.execute(select(DesignRender).where(DesignRender.view == "window"))
        ).scalar_one()
        assert json.loads(stored.prompt)["base_key"].startswith("renders/")
    assert seen[0] is None and seen[1] is not None  # ракурс рисуется по общему виду
    p = (await client.get(base, headers=w.customer)).json()
    views = sorted(x["view"] for x in p["renders"] if x["room_key"] == room)
    assert views == ["main", "window"]
    # Повторный заказ того же ракурса ничего не добавляет.
    await order({"room_key": room, "view": "window"})
    async for db in get_session():
        n = len((await db.execute(select(DesignRender))).scalars().all())
        assert n == 2

    # Выключатель в админке.
    a = (await client.get("/api/v1/admin/ai", headers=admin)).json()["settings"]
    r = await client.put(
        "/api/v1/admin/ai", json={**a, "extra_views": False}, headers={**admin, **idem()}
    )
    assert r.status_code == 200
    assert (await order({"room_key": room, "view": "door"})).status_code == 409
