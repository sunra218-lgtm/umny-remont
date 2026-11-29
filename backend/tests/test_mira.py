"""Мира умнее в разговоре: знает объект целиком, помнит разговор, не выдумывает цены."""

import uuid
from datetime import date

import pytest
from httpx import AsyncClient

from app.core.db import get_session
from app.models import RepairObject, Stage
from app.models.enums import ObjectStatus, StageStatus
from app.modules.ai import llm
from app.modules.design import designer, service
from tests.conftest import idem
from tests.scenario import build_world, post
from tests.test_field import media_dir  # noqa: F401


def test_foreign_prices() -> None:
    data = "Ламинат — 1 200 ₽/м²; дешевле: Ламинат эконом — 800 ₽/м²\nИтого 450 000 ₽."
    assert designer.foreign_prices("Ламинат стоит 1 200 ₽ за метр.", data) == []
    # Разница и сумма двух цен из данных — это подсчёт Миры, а не выдумка.
    assert designer.foreign_prices("Экономия 400 ₽ на метре.", data) == []
    assert designer.foreign_prices("Всего около 450 тыс. ₽.", data) == []
    assert designer.foreign_prices("В среднем по Москве 3 500 ₽/м².", data) == [3500]
    assert designer.foreign_prices("Ремонт выйдет в 1,5–2 млн рублей.", data) == [
        1_500_000,
        2_000_000,
    ]
    # Без данных любая заметная сумма — выдумка.
    assert designer.foreign_prices("Это 2000 руб.", "") == [2000]


def _fake(replies: list[str], calls: list[dict[str, object]]):  # type: ignore[no-untyped-def]
    async def fake_complete(a, system, messages, **kw):  # type: ignore[no-untyped-def]
        calls.append({"system": system, "messages": list(messages)})
        return llm.Reply(text=replies[min(len(calls) - 1, len(replies) - 1)], by="tunnel")

    return fake_complete


async def test_mira_remembers_and_knows_object(  # type: ignore[no-untyped-def]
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
    await client.put(base, json={"style": "scandi"}, headers={**w.customer, **idem()})

    calls: list[dict[str, object]] = []
    monkeypatch.setattr(
        llm,
        "complete",
        _fake(["У вас кот — возьмите ламинат 33 класса.", "Да, помню про кота."], calls),
    )
    r = await post(
        client,
        f"{base}/designer/chat",
        w.customer,
        {"text": "У нас кот, мой номер +7 916 000-11-22. Какой пол в гостиную?"},
    )
    assert r.status_code == 200, r.text
    assert r.json()["by"] == "tunnel"
    system = str(calls[0]["system"])
    # Объект целиком: стиль, комнаты, варианты из каталога с ценами, где клиент сейчас.
    assert "Скандинавский" in system and "Другие варианты из каталога" in system
    assert "Объект: новый объект" in system and "Следующий шаг на платформе" in system
    assert "«Заменить»" in system

    r = await post(
        client, f"{base}/designer/chat", w.customer, {"text": "А вы помните, кто у нас?"}
    )
    assert r.json()["reply"] == "Да, помню про кота."
    # Во второй раз модель видит первый вопрос и свой ответ — без телефона.
    second = calls[1]["messages"]
    assert [m["role"] for m in second] == ["user", "assistant", "user"]  # type: ignore[index, union-attr]
    assert "кот" in second[0]["text"] and "+7 916" not in second[0]["text"]  # type: ignore[index]

    # История на сервере: переживает перезагрузку страницы, у каждого участника своя.
    h = (await client.get(f"{base}/designer/history", headers=w.customer)).json()["messages"]
    assert [m["role"] for m in h] == ["user", "assistant", "user", "assistant"]
    assert "[телефон]" in h[0]["text"] and "916" not in h[0]["text"]
    other = (await client.get(f"{base}/designer/history", headers=w.boss)).json()
    assert other["messages"] == []
    stranger = await client.get(f"{base}/designer/history", headers=w.stranger)
    assert stranger.status_code in (403, 404)

    r = await client.delete(f"{base}/designer/history", headers={**w.customer, **idem()})
    assert r.status_code == 204
    h = (await client.get(f"{base}/designer/history", headers=w.customer)).json()["messages"]
    assert h == []


async def test_mira_does_not_invent_prices(  # type: ignore[no-untyped-def]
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
    await client.put(base, json={"style": "scandi"}, headers={**w.customer, **idem()})

    # Выдумала цену — переспросили, второй ответ честный.
    calls: list[dict[str, object]] = []
    monkeypatch.setattr(
        llm,
        "complete",
        _fake(["На рынке такой пол стоит 9 999 ₽/м².", "Точную цену покажет смета."], calls),
    )
    r = await post(client, f"{base}/designer/chat", w.customer, {"text": "Сколько стоит паркет?"})
    assert r.json()["reply"] == "Точную цену покажет смета." and len(calls) == 2
    fix = calls[1]["messages"][-1]["text"]  # type: ignore[index]
    assert "9 999 ₽" in fix and "Данные" in fix

    # Выдумала дважды — отвечаем по правилам, ни одной чужой цены.
    calls.clear()
    monkeypatch.setattr(llm, "complete", _fake(["Примерно 7 777 777 ₽."], calls))
    r = await post(client, f"{base}/designer/chat", w.customer, {"text": "Сколько всё стоит?"})
    assert r.json()["by"] == "rules" and "7 777 777" not in r.json()["reply"]
    assert "Предварительная оценка" in r.json()["reply"]

    # Разметку модели чистим: окно чата показывает простой текст.
    calls.clear()
    monkeypatch.setattr(llm, "complete", _fake(["**Совет:**\n* ламинат\n* плитка"], calls))
    r = await post(client, f"{base}/designer/chat", w.customer, {"text": "Что на пол?"})
    assert r.json()["reply"] == "Совет:\n— ламинат\n— плитка"


async def test_mira_follows_repair_stages(  # type: ignore[no-untyped-def]
    client: AsyncClient,
    admin: dict[str, str],
    engine,
    media_dir,  # noqa: F811
) -> None:
    async for db in get_session():
        await service.seed_materials(db)
    w = await build_world(client, admin)
    base = f"/api/v1/objects/{w.object_id}/design"
    await client.put(base, json={"style": "scandi"}, headers={**w.customer, **idem()})
    async for db in get_session():
        obj = await db.get(RepairObject, uuid.UUID(w.object_id))
        assert obj is not None
        obj.status = ObjectStatus.active
        db.add_all(
            [
                Stage(
                    object_id=obj.id,
                    seq=1,
                    title="Демонтаж",
                    status=StageStatus.accepted,
                    work_budget_kop=4_000_000,
                    material_budget_kop=0,
                    planned_start=date(2026, 12, 1),
                    planned_end=date(2026, 12, 5),
                ),
                Stage(
                    object_id=obj.id,
                    seq=2,
                    title="Электрика",
                    status=StageStatus.acceptance,
                    work_budget_kop=6_000_000,
                    material_budget_kop=2_500_000,
                    planned_start=date(2026, 12, 6),
                    planned_end=date(2026, 12, 15),
                ),
            ]
        )
        await db.commit()

    d = (await client.get(f"{base}/designer", headers=w.customer)).json()
    assert "Электрика" in d["next_step"] and "приёмки" in d["next_step"]

    # Без нейросети на вопрос о сроках — этапы с датами из графика.
    r = await post(client, f"{base}/designer/chat", w.customer, {"text": "Какие сроки?"})
    reply = r.json()["reply"]
    assert r.json()["by"] == "rules"
    assert "Демонтаж — принят" in reply and "06.12.2026–15.12.2026" in reply
    assert "Электрика" in r.json()["next_step"]
