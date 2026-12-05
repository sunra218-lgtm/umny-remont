"""Мира (виртуальный дизайнер), выбор нейросетей в админке и обезличивание."""

import base64
import json

import httpx
import pytest
from httpx import AsyncClient

from app.core.config import get_settings
from app.core.db import get_session
from app.modules.ai import images, llm, privacy
from app.modules.ai import settings as ai
from app.modules.design import designer, jobs, service
from tests.conftest import idem
from tests.scenario import build_world, post
from tests.test_field import media_dir, photo  # noqa: F401


def _ai(**kw: object) -> ai.AiSettings:
    return ai.AiSettings(**{**ai.defaults().model_dump(), **kw})


def test_scrub_and_brief() -> None:
    dirty = "Иван, +7 (916) 123-45-67, ivan@mail.ru, ул. Новая 1, кв. 10, паспорт 4510123456"
    clean = privacy.scrub(dirty)
    for bad in ("916", "ivan@", "Новая 1", "кв. 10", "4510123456"):
        assert bad not in clean
    # Материалы и цвета не ломаются.
    assert privacy.scrub("Ламинат дуб 8 мм, #123456") == "Ламинат дуб 8 мм, #123456"

    brief = {
        "room": "Комната Маши",  # название пишет заказчик — наружу не уходит
        "type": "kids",
        "area_m2": 12.34,
        "finishes": {"floor": {"title": "Ламинат дуб", "color": "#C8A27A", "pattern": "plank"}},
    }
    b = privacy.brief_for_ai("scandi", brief)
    text = json.dumps(b, ensure_ascii=False) + privacy.prompt_en(b) + privacy.prompt_ru(b)
    assert "Маши" not in text and b["room_type"] == "kids" and b["area_m2"] == 12.3
    assert "kids room" in privacy.prompt_en(b) and "#C8A27A" in privacy.prompt_en(b)
    assert "детская" in privacy.prompt_ru(b)


def test_names_removed() -> None:
    """ФИО ИП и имя клиента из профиля не уходят в модель."""
    clean = privacy.scrub("Бригада ИП Петров Сергей Иванович, ИП Козлов С. И., ООО Ромашка")
    assert "Петров" not in clean and "Козлов" not in clean
    assert "ООО Ромашка" in clean
    text = privacy.forget_names(
        "Я Анна Смирнова, Анне нужен тёплый пол. Аннотация к ламинату.", "Анна Смирнова"
    )
    assert "Анн" not in text.replace("Аннотация", "") and "Смирнов" not in text
    assert "Аннотация" in text and "ламинату" in text
    assert privacy.forget_names("Ламинат дуб", None) == "Ламинат дуб"


def test_chains(monkeypatch: pytest.MonkeyPatch) -> None:
    s = get_settings()
    for k in ("yandex_api_key", "yandex_folder_id", "gigachat_auth_key", "openai_api_key"):
        monkeypatch.setattr(s, k, None)
    assert ai.image_chain(_ai()) == [] and ai.llm_chain(_ai()) == []
    monkeypatch.setattr(s, "yandex_api_key", "k")
    monkeypatch.setattr(s, "yandex_folder_id", "f")
    assert ai.image_chain(_ai()) == ["yandexart"]
    monkeypatch.setattr(s, "openai_api_key", "sk")
    # По умолчанию OpenAI, YandexART — запасной.
    assert ai.image_chain(_ai()) == ["openai", "yandexart"]
    assert ai.image_chain(_ai(image="flux")) == ["yandexart"]  # у Flux нет ключа
    assert ai.image_chain(_ai(image="preview")) == []
    monkeypatch.setattr(s, "gigachat_auth_key", "g")
    # Сначала российские модели, туннель — последним.
    assert ai.llm_chain(_ai()) == ["yandexgpt", "gigachat", "tunnel"]
    assert ai.llm_chain(_ai(llm="gigachat")) == ["gigachat"]
    assert ai.llm_chain(_ai(llm="tunnel")) == ["tunnel"]
    assert ai.llm_chain(_ai(llm="off")) == []
    with pytest.raises(ValueError):
        _ai(openai_model="gpt image; rm -rf")


STORED = json.dumps(
    {
        "style": "japandi",
        "room_type": "kitchen",
        "area_m2": 9.8,
        "finishes": {"floor": {"title": "Керамогранит", "color": "#AAAAAA", "pattern": "tile60"}},
    }
)


async def test_image_clients(monkeypatch: pytest.MonkeyPatch) -> None:
    s = get_settings()
    monkeypatch.setattr(s, "openai_api_key", "sk")
    monkeypatch.setattr(s, "openai_base_url", "https://tunnel.example/v1/")
    monkeypatch.setattr(s, "flux_api_key", "fx")
    monkeypatch.setattr(s, "yandex_api_key", "k")
    monkeypatch.setattr(s, "yandex_folder_id", "f")
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        path = request.url.path
        if path == "/v1/images/generations":
            assert request.url.host == "tunnel.example"
            assert request.headers["Authorization"] == "Bearer sk"
            body = json.loads(request.content)
            assert body["model"] == "gpt-image-2" and "kitchen" in body["prompt"]
            return httpx.Response(
                200, json={"data": [{"b64_json": base64.b64encode(b"oa").decode()}]}
            )
        if path == "/v1/flux-pro-1.1":
            assert request.headers["x-key"] == "fx"
            return httpx.Response(200, json={"id": "f1", "polling_url": "https://x"})
        if path == "/v1/get_result":
            return httpx.Response(
                200, json={"status": "Ready", "result": {"sample": "https://cdn.example/1.jpg"}}
            )
        if path == "/1.jpg":
            return httpx.Response(200, content=b"fx-img")
        if path.endswith("imageGenerationAsync"):
            assert "кухня" in json.loads(request.content)["messages"][0]["text"]
            return httpx.Response(200, json={"id": "op-1"})
        if "/operations/" in path:
            return httpx.Response(200, json={"done": True, "response": {"image": "aGk="}})
        return httpx.Response(404)

    t = httpx.MockTransport(handler)
    a = _ai()
    assert (await images.start("openai", STORED, 1, a, transport=t)).image == b"oa"
    flux = await images.start("flux", STORED, 1, a, transport=t)
    assert flux.op == "flux:f1" and await images.poll(flux.op, transport=t) == b"fx-img"
    ya = await images.start("yandexart", STORED, 1, a, transport=t)
    assert ya.op == "ya:op-1" and await images.poll(ya.op, transport=t) == b"hi"
    assert await images.poll("op-1", transport=t) == b"hi"  # старые номера без приставки
    # Старое описание (до обезличивания) за границу не отправляем.
    with pytest.raises(images.ImageError):
        await images.start("openai", "Кухня Маши", 1, a, transport=t)
    # Ни в один сервис не ушли контакты.
    assert not any(b"+7" in r.content or b"@" in r.content for r in seen)


async def test_llm_clients(monkeypatch: pytest.MonkeyPatch) -> None:
    s = get_settings()
    monkeypatch.setattr(s, "yandex_api_key", "k")
    monkeypatch.setattr(s, "yandex_folder_id", "f")
    monkeypatch.setattr(s, "gigachat_auth_key", "Z2lnYQ==")
    llm._giga_token.clear()
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.host)
        if request.url.host == "llm.api.cloud.yandex.net":
            return httpx.Response(500)
        if request.url.path == "/api/v2/oauth":
            assert request.headers["Authorization"] == "Basic Z2lnYQ=="
            return httpx.Response(200, json={"access_token": "tok", "expires_at": 9e15})
        assert request.headers["Authorization"] == "Bearer tok"
        body = json.loads(request.content)
        assert body["model"] == "GigaChat-2-Pro" and body["messages"][0]["role"] == "system"
        return httpx.Response(200, json={"choices": [{"message": {"content": "Привет"}}]})

    t = httpx.MockTransport(handler)
    # YandexGPT упал — ответил GigaChat.
    r = await llm.complete(_ai(), "sys", [{"role": "user", "text": "?"}], transport=t)
    assert r.by == "gigachat" and r.text == "Привет"
    await llm.complete(_ai(llm="gigachat"), "sys", [{"role": "user", "text": "?"}], transport=t)
    assert calls.count("ngw.devices.sberbank.ru") == 1  # токен переиспользуется
    with pytest.raises(llm.LlmError):
        await llm.complete(_ai(llm="yandexgpt"), "s", [{"role": "user", "text": "?"}], transport=t)


async def test_llm_tunnel(monkeypatch: pytest.MonkeyPatch) -> None:
    s = get_settings()
    monkeypatch.setattr(s, "openai_api_key", "sk-smart-test")
    monkeypatch.setattr(s, "openai_base_url", "https://tunnel.example/v1")
    sent: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "https://tunnel.example/v1/chat/completions"
        assert request.headers["Authorization"] == "Bearer sk-smart-test"
        sent.append(json.loads(request.content))
        return httpx.Response(200, json={"choices": [{"message": {"content": "Ламинат"}}]})

    t = httpx.MockTransport(handler)
    msgs = [{"role": "user", "text": "Звоните +7 999 123-45-67, ул. Ленина д. 5"}]
    r = await llm.complete(_ai(llm="tunnel"), "Стиль: лофт", msgs, transport=t)
    assert r.by == "tunnel" and r.text == "Ламинат"
    body = sent[0]
    assert body["model"] == "gpt-4o-mini"
    # За границу — без телефона и адреса.
    text = json.dumps(body, ensure_ascii=False)
    assert "999" not in text and "Ленина д. 5" not in text and "[телефон]" in text


async def test_designer_chat_and_admin(  # type: ignore[no-untyped-def]
    client: AsyncClient,
    admin: dict[str, str],
    engine,
    media_dir,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async for db in get_session():
        await service.seed_materials(db)
    w = await build_world(client, admin)
    base = f"/api/v1/objects/{w.object_id}/design"

    d = (await client.get(f"{base}/designer", headers=w.customer)).json()
    assert d["name"] == "Мира" and d["step"] == 0 and not d["ai"]
    assert (await client.get(f"{base}/designer", headers=w.stranger)).status_code in (403, 404)

    await client.put(base, json={"style": "scandi"}, headers={**w.customer, **idem()})
    d = (await client.get(f"{base}/designer", headers=w.customer)).json()
    # Комнаты и отделка подобраны сами, бригада объекта уже есть — осталось собрать смету.
    assert d["step"] == 4 and "смету" in d["next_step"]

    # Без нейросети — ответ по правилам, с цифрами из проекта.
    r = await post(
        client,
        f"{base}/designer/chat",
        w.customer,
        {"messages": [{"role": "user", "text": "Сколько стоит?"}]},
    )
    assert r.status_code == 200, r.text
    assert r.json()["by"] == "rules" and "₽" in r.json()["reply"]

    # С нейросетью: в модель уходит проект без адреса и телефонов.
    sent: dict[str, object] = {}

    async def fake_complete(a, system, messages, **kw):  # type: ignore[no-untyped-def]
        sent.update(system=system, messages=messages)
        return llm.Reply(text="Предлагаю светлый дуб.", by="yandexgpt")

    monkeypatch.setattr(llm, "complete", fake_complete)
    msg = "Мой телефон +7 916 000-11-22, адрес ул. Новая 1. Какой пол выбрать?"
    r = await post(
        client, f"{base}/designer/chat", w.customer, {"messages": [{"role": "user", "text": msg}]}
    )
    assert r.json() == {
        "reply": "Предлагаю светлый дуб.",
        "by": "yandexgpt",
        "step": 4,
        "next_step": designer.STEPS[4][1],
    }
    everything = json.dumps(sent, ensure_ascii=False)
    assert "Мира" in str(sent["system"]) and "Скандинавский" in str(sent["system"])
    assert "+7 916" not in everything and "Новая" not in everything and "кв. 10" not in everything

    # Админка: выбор нейросетей и версии модели; ключи не показываются.
    assert (await client.get("/api/v1/admin/ai", headers=w.customer)).status_code == 403
    a = (await client.get("/api/v1/admin/ai", headers=admin)).json()
    assert a["settings"]["image"] == "auto" and a["settings"]["openai_model"] == "gpt-image-2"
    assert "sk" not in json.dumps(a)
    new = {**a["settings"], "image": "openai", "openai_model": "gpt-image-1.5"}
    r = await client.put("/api/v1/admin/ai", json=new, headers={**admin, **idem()})
    assert r.status_code == 200, r.text
    assert (await client.get("/api/v1/admin/ai", headers=admin)).json()["settings"][
        "openai_model"
    ] == "gpt-image-1.5"
    bad = {**new, "openai_model": "x y"}
    assert (
        await client.put("/api/v1/admin/ai", json=bad, headers={**admin, **idem()})
    ).status_code == 422


async def test_render_fallback_to_yandexart(  # type: ignore[no-untyped-def]
    client: AsyncClient,
    admin: dict[str, str],
    engine,
    media_dir,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    s = get_settings()
    monkeypatch.setattr(s, "openai_api_key", "sk")
    monkeypatch.setattr(s, "yandex_api_key", "k")
    monkeypatch.setattr(s, "yandex_folder_id", "f")
    async for db in get_session():
        await service.seed_materials(db)
    w = await build_world(client, admin)
    base = f"/api/v1/objects/{w.object_id}/design"
    await client.put(base, json={"style": "loft"}, headers={**w.customer, **idem()})
    used: list[str] = []

    async def fake_start(provider, stored, seed, a):  # type: ignore[no-untyped-def]
        used.append(provider)
        assert "Новая" not in stored and "+7" not in stored
        if provider == "openai":
            raise httpx.ConnectError("туннель не отвечает")
        return images.Started(provider, op="ya:1")

    async def fake_poll(op):  # type: ignore[no-untyped-def]
        return photo(3)

    monkeypatch.setattr(images, "start", fake_start)
    monkeypatch.setattr(images, "poll", fake_poll)
    p = (await post(client, f"{base}/renders", w.customer)).json()
    n = len(p["renders"])
    assert n > 0
    async for db in get_session():
        await jobs.process_renders(db)
        assert await jobs.process_renders(db) == n
    assert used == ["openai", "yandexart"] * n


async def test_tunnel_in_admin(  # type: ignore[no-untyped-def]
    client: AsyncClient,
    admin: dict[str, str],
    engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.models import SiteSetting
    from app.modules.ai import router as ai_router

    monkeypatch.setattr(get_settings(), "openai_api_key", None)
    url = "/api/v1/admin/ai/tunnel"
    body = {"base_url": "https://tunnel.example/v1", "key": "sk-smart-secret-1234"}
    r = await client.put(url, json=body, headers={**admin, **idem()})
    assert r.status_code == 200, r.text
    out = r.json()
    assert "secret" not in json.dumps(out) and out["openai_key_hint"] == "…1234"
    assert out["openai_base_url"] == "https://tunnel.example/v1" and out["tunnel_from_admin"]
    assert {p["key"]: p["has_key"] for p in out["providers"]}["openai"]
    # В базе ключ только зашифрованный.
    async for db in get_session():
        row = await db.get(SiteSetting, "ai_tunnel")
        assert row is not None and "secret" not in json.dumps(row.value)
        a = await ai.load(db)
        assert ai.openai_key(a) == "sk-smart-secret-1234" and ai.image_chain(a)[0] == "openai"
    # Сменить адрес, не трогая ключ; потом убрать ключ.
    r = await client.put(url, json={"base_url": None}, headers={**admin, **idem()})
    assert r.json()["openai_key_hint"] == "…1234"
    assert r.json()["openai_base_url"] == "https://api.openai.com/v1"
    bad = await client.put(url, json={"base_url": "http://x"}, headers={**admin, **idem()})
    assert bad.status_code == 422
    r = await client.put(url, json={"clear_key": True}, headers={**admin, **idem()})
    assert r.json()["openai_key_hint"] is None

    # Проверка туннеля: список моделей.
    def models(request: httpx.Request) -> httpx.Response:
        if request.headers["Authorization"] != "Bearer good":
            return httpx.Response(401)
        return httpx.Response(
            200, json={"data": [{"id": "gpt-6.1"}, {"id": "gpt-image-2"}, {"id": "flux-dev"}]}
        )

    t = httpx.MockTransport(models)
    ok = await ai_router.models_check("https://t/v1", "good", "gpt-image-2", transport=t)
    assert ok.ok and ok.model_found and ok.image_models == ["flux-dev", "gpt-image-2"]
    miss = await ai_router.models_check("https://t/v1", "good", "gpt-image-9", transport=t)
    assert miss.ok and not miss.model_found and "flux-dev" in miss.message
    assert not (await ai_router.models_check("https://t/v1", "bad", "x", transport=t)).ok
    r = await client.post("/api/v1/admin/ai/check", headers={**admin, **idem()})
    assert r.status_code == 200 and r.json() == {
        "ok": False,
        "message": "Ключ не задан",
        "image_models": [],
        "models_total": 0,
        "model_found": None,
    }
