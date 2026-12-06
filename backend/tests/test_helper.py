"""Мира-помощник на всех страницах: роли, подсказки по странице, голос, выключатели."""

import json

import pytest
from httpx import AsyncClient

from app.core.config import get_settings
from app.modules.ai import llm
from app.modules.ai import settings as ai_settings
from app.modules.helper import knowledge as kb
from app.modules.helper import speech
from tests.conftest import idem, login

API = "/api/v1"


def test_paths_and_topics() -> None:
    oid = "0b1c2d3e-4f50-6172-8394-a5b6c7d8e9f0"
    assert kb.normalize_path(f"/objects/{oid}/design?x=1") == "/objects/:id/design"
    assert kb.page_for(f"/objects/{oid}").title == "Страница объекта"  # type: ignore[union-attr]
    assert kb.page_for(f"/stages/{oid}").title == "Этап ремонта"  # type: ignore[union-attr]
    assert kb.page_for("/l/abcDEF123").title == "Приложение бригады"  # type: ignore[union-attr]
    assert kb.topics_for("Как подписать договор?")[0].text.startswith("Договор")


async def test_guest_rules_answer(client: AsyncClient) -> None:
    cfg = (await client.get(f"{API}/helper/config", params={"path": "/"})).json()
    assert cfg["enabled"] and cfg["role"] == "guest" and cfg["voice_input"] == "browser"

    page = {"path": "/login", "buttons": ["Получить код", "Войти"], "fields": ["Телефон"]}
    r = await client.post(
        f"{API}/helper/ask", headers=idem(), json={"text": "Как войти?", "page": page}
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["by"] == "rules" and body["role"] == "guest"
    assert "«Получить код»" in body["reply"] and "Получить код" in body["points"]

    # Приложение бригады без входа — помощник говорит со строителем.
    r = await client.post(
        f"{API}/helper/ask",
        headers=idem(),
        json={"text": "что тут делать?", "page": {"path": "/lite"}},
    )
    assert r.json()["role"] == "builder" and "Фотоотчёт" in r.json()["reply"]


async def test_ai_answer_is_clean(client: AsyncClient, monkeypatch: pytest.MonkeyPatch) -> None:
    sent: dict[str, object] = {}

    async def fake_complete(a, system, messages, **kw):  # type: ignore[no-untyped-def]
        sent.update(system=system, messages=messages)
        return llm.Reply(text="**Нажмите** «Принять работы и подписать».", by="tunnel")

    monkeypatch.setattr(ai_settings, "llm_chain", lambda a: ["tunnel"])
    monkeypatch.setattr(llm, "complete", fake_complete)
    headers = await login(client, "+79990000077")
    page = {
        "path": "/stages/0b1c2d3e-4f50-6172-8394-a5b6c7d8e9f0",
        "buttons": ["Принять работы и подписать", "Что не так", "Позвонить +7 916 111-22-33"],
        "headings": ["Этап «Электрика»"],
    }
    history = [
        {"role": "user", "text": "мой адрес ул. Новая 5"},
        {"role": "assistant", "text": "ок"},
    ]
    r = await client.post(
        f"{API}/helper/ask",
        headers={**headers, **idem()},
        json={"text": "Как принять этап? тел 89161234567", "page": page, "history": history},
    )
    assert r.status_code == 200, r.text
    assert r.json() == {
        "reply": "Нажмите «Принять работы и подписать».",
        "by": "tunnel",
        "role": "customer",
        "points": ["Принять работы и подписать"],
    }
    everything = json.dumps(sent, ensure_ascii=False)
    for bad in ("916", "Новая 5", "0b1c2d3e"):
        assert bad not in everything
    assert "Этап ремонта" in str(sent["system"]) and "Заказчик" in str(sent["system"])


async def test_switches(client: AsyncClient, admin: dict[str, str]) -> None:
    out = (await client.get(f"{API}/admin/helper", headers=admin)).json()
    assert out["settings"]["enabled"] and out["settings"]["roles"]["builder"]
    assert out["role_titles"]["inspector"].startswith("Приёмщик")

    # Админ на своей странице — роль «админ».
    cfg = await client.get(f"{API}/helper/config", headers=admin, params={"path": "/admin"})
    assert cfg.json()["role"] == "admin"

    s = out["settings"] | {"roles": {**out["settings"]["roles"], "guest": False}}
    s["voice_input"] = "off"
    r = await client.put(f"{API}/admin/helper", headers={**admin, **idem()}, json=s)
    assert r.status_code == 200, r.text
    cfg = (await client.get(f"{API}/helper/config")).json()
    assert cfg["enabled"] is False and cfg["voice_input"] == "off"
    r = await client.post(f"{API}/helper/ask", headers=idem(), json={"text": "привет"})
    assert r.status_code == 403
    # Остальным ролям помощник по-прежнему доступен.
    cfg = await client.get(f"{API}/helper/config", headers=admin, params={"path": "/admin"})
    assert cfg.json()["enabled"] and cfg.json()["voice_input"] == "off"

    r = await client.put(
        f"{API}/admin/helper", headers={**admin, **idem()}, json=s | {"enabled": False}
    )
    cfg = await client.get(f"{API}/helper/config", headers=admin)
    assert cfg.json()["enabled"] is False

    # Не админ настройки не меняет.
    user = await login(client, "+79990000078")
    assert (
        await client.put(f"{API}/admin/helper", headers={**user, **idem()}, json=s)
    ).status_code == 403


async def test_voice(
    client: AsyncClient, admin: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # Без ключа Яндекса голосом занимается браузер, сервер не распознаёт.
    assert (
        await client.post(f"{API}/helper/stt", headers=idem(), content=b"\0\0")
    ).status_code == 409

    s = get_settings()
    monkeypatch.setattr(s, "yandex_api_key", "k")
    monkeypatch.setattr(s, "yandex_folder_id", "f")

    async def fake_recognize(audio: bytes, rate: int = 16000, transport=None) -> str:  # type: ignore[no-untyped-def]
        assert audio == b"\1\2" and rate == 16000
        return "как подписать договор"

    async def fake_synth(text: str, voice: str, transport=None) -> bytes:  # type: ignore[no-untyped-def]
        assert voice == "alena"
        return b"ID3mp3"

    monkeypatch.setattr(speech, "recognize", fake_recognize)
    monkeypatch.setattr(speech, "synthesize", fake_synth)
    cfg = (await client.get(f"{API}/helper/config")).json()
    assert cfg["voice_input"] == "yandex" and cfg["voice_output"] == "yandex"
    r = await client.post(f"{API}/helper/stt", headers=idem(), content=b"\1\2")
    assert r.json() == {"text": "как подписать договор"}
    assert (await client.post(f"{API}/helper/stt", headers=idem(), content=b"")).status_code == 422
    r = await client.post(f"{API}/helper/tts", headers=idem(), json={"text": "Здравствуйте"})
    assert r.status_code == 200 and r.content == b"ID3mp3"
    assert r.headers["content-type"] == "audio/mpeg"

    # Озвучку можно оставить браузеру.
    s2 = (await client.get(f"{API}/admin/helper", headers=admin)).json()["settings"]
    await client.put(
        f"{API}/admin/helper", headers={**admin, **idem()}, json=s2 | {"voice_output": "browser"}
    )
    assert (
        await client.post(f"{API}/helper/tts", headers=idem(), json={"text": "x"})
    ).status_code == 409


async def test_rate_limit(client: AsyncClient, admin: dict[str, str]) -> None:
    s = (await client.get(f"{API}/admin/helper", headers=admin)).json()["settings"]
    await client.put(
        f"{API}/admin/helper", headers={**admin, **idem()}, json=s | {"questions_per_hour": 2}
    )
    for _ in range(2):
        assert (
            await client.post(f"{API}/helper/ask", headers=idem(), json={"text": "?"})
        ).status_code == 200
    assert (
        await client.post(f"{API}/helper/ask", headers=idem(), json={"text": "?"})
    ).status_code == 429
