"""Готовность к запуску: SMS.ru, боевые настройки, потолок расхода на нейросети."""

import httpx
import pytest
from httpx import AsyncClient

from app.core.config import Settings, get_settings
from app.core.db import get_session
from app.core.problems import Problem
from app.modules.ai import llm
from app.modules.auth import sms
from app.modules.design import service
from tests.conftest import idem
from tests.scenario import build_world, post

PROD = dict(
    env="prod",
    otp_debug=False,
    jwt_secret="x" * 40,
    bank_webhook_secret="y" * 40,
    cookie_secure=True,
    public_base_url="https://moonra.pro",
    sms_provider="smsru",
    smsru_api_id="api",
)


def test_prod_settings() -> None:
    Settings(**PROD)
    with pytest.raises(ValueError, match="СМС"):
        Settings(**{**PROD, "sms_provider": "console"})
    with pytest.raises(ValueError, match="SMSRU_API_ID"):
        Settings(**{**PROD, "smsru_api_id": None})
    # Модели сервиса хватает терминала оплаты услуг, ключи выплат не обязательны.
    Settings(**PROD, bank_backend="tbank", tbank_charge_terminal_key="T", tbank_charge_password="p")
    with pytest.raises(ValueError, match="терминала оплаты"):
        Settings(**PROD, bank_backend="tbank")


async def test_smsru(monkeypatch: pytest.MonkeyPatch) -> None:
    s = get_settings()
    monkeypatch.setattr(s, "smsru_api_id", "API")
    monkeypatch.setattr(s, "sms_sender", "moonra")
    seen: list[dict[str, str]] = []

    def ok(request: httpx.Request) -> httpx.Response:
        seen.append(dict(httpx.QueryParams(request.content.decode())))
        return httpx.Response(
            200,
            json={"status": "OK", "sms": {"79161234567": {"status": "OK", "sms_id": "1"}}},
        )

    await sms.SmsRuSender(httpx.MockTransport(ok)).send("+79161234567", "Код 1234")
    assert seen == [
        {"api_id": "API", "to": "79161234567", "msg": "Код 1234", "json": "1", "from": "moonra"}
    ]

    def bad(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "status": "OK",
                "sms": {
                    "79161234567": {"status": "ERROR", "status_code": 207, "status_text": "Нет"}
                },
            },
        )

    with pytest.raises(Problem) as e:
        await sms.SmsRuSender(httpx.MockTransport(bad)).send("+79161234567", "x")
    assert e.value.status == 502

    calls = 0

    def down(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        raise httpx.ConnectError("нет сети")

    with pytest.raises(Problem):
        await sms.SmsRuSender(httpx.MockTransport(down)).send("+79161234567", "x")
    assert calls == 2  # одна повторная попытка


async def test_ai_limits_and_readiness(  # type: ignore[no-untyped-def]
    client: AsyncClient,
    admin: dict[str, str],
    engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    s = get_settings()
    monkeypatch.setattr(s, "openai_api_key", "sk")
    async for db in get_session():
        await service.seed_materials(db)
    w = await build_world(client, admin)
    base = f"/api/v1/objects/{w.object_id}/design"
    await client.put(base, json={"style": "loft"}, headers={**w.customer, **idem()})

    a = (await client.get("/api/v1/admin/ai", headers=admin)).json()
    assert a["settings"]["limits_on"] is True and a["images_month"] == 0
    new = {**a["settings"], "images_per_object_month": 1, "mira_per_user_day": 1}
    r = await client.put("/api/v1/admin/ai", json=new, headers={**admin, **idem()})
    assert r.status_code == 200, r.text

    p = (await client.get(base, headers=w.customer)).json()
    rooms = [x["key"] for x in p["rooms"]]
    assert len(rooms) >= 2
    one = await post(client, f"{base}/renders", w.customer, {"room_key": rooms[0]})
    assert one.status_code == 200, one.text
    two = await post(client, f"{base}/renders", w.customer, {"room_key": rooms[1]})
    assert two.status_code == 429 and two.json()["type"].endswith("ai-limit-object")

    async def fake_complete(a, system, messages, **kw):  # type: ignore[no-untyped-def]
        return llm.Reply(text="Светлый дуб.", by="tunnel")

    monkeypatch.setattr(llm, "complete", fake_complete)
    chat = f"{base}/designer/chat"
    body = {"messages": [{"role": "user", "text": "Какой пол?"}]}
    assert (await post(client, chat, w.customer, body)).status_code == 200
    r = await post(client, chat, w.customer, body)
    assert r.status_code == 429 and r.json()["type"].endswith("ai-limit-mira")

    # Выключатель снимает лимиты.
    r = await client.put(
        "/api/v1/admin/ai", json={**new, "limits_on": False}, headers={**admin, **idem()}
    )
    r = await post(client, f"{base}/renders", w.customer, {"room_key": rooms[1]})
    assert r.status_code == 200
    assert (await post(client, chat, w.customer, body)).status_code == 200

    # Готовность: тестовый режим, СМС в журнал, имитация банка, копий ещё нет.
    assert (await client.get("/api/v1/admin/readiness", headers=w.customer)).status_code == 403
    rd = (await client.get("/api/v1/admin/readiness", headers=admin)).json()
    checks = {c["key"]: c for c in rd["checks"]}
    assert rd["ready"] is False and rd["images_month"] == 2
    assert not checks["sms"]["ok"] and not checks["backup"]["ok"] and not checks["ai_limits"]["ok"]
    async for db in get_session():
        from sqlalchemy import text

        await db.execute(
            text(
                "INSERT INTO site_settings (key, value, updated_at) VALUES ('backup_last',"
                " jsonb_build_object('at', now(), 'offsite', true), now())"
            )
        )
        await db.commit()
    rd = (await client.get("/api/v1/admin/readiness", headers=admin)).json()
    checks = {c["key"]: c for c in rd["checks"]}
    assert checks["backup"]["ok"] and checks["backup_offsite"]["ok"]
