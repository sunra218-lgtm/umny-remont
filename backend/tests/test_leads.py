"""Заявки с публичного сайта."""

from httpx import AsyncClient

from app.core.config import get_settings
from tests.conftest import idem

LEAD = {
    "audience": "client",
    "name": "Анна",
    "phone": "8 (916) 123-45-67",
    "channel": "telegram",
    "details": {"Площадь": "54 м²", "Пакет": "Комфорт"},
    "page": "/",
    "consent": True,
}


async def test_lead_saved_and_listed(client: AsyncClient, admin: dict[str, str]) -> None:
    r = await client.post("/api/v1/leads", json=LEAD, headers=idem())
    assert r.status_code == 201, r.text
    page = (await client.get("/api/v1/admin/leads", headers=admin)).json()
    lead = page["items"][0]
    assert lead["phone"] == "+79161234567"
    assert lead["details"]["Пакет"] == "Комфорт"
    assert lead["status"] == "new"

    r = await client.post(
        f"/api/v1/admin/leads/{lead['id']}/status",
        json={"status": "in_work"},
        headers={**admin, **idem()},
    )
    assert r.json()["status"] == "in_work"
    only_builders = await client.get("/api/v1/admin/leads?audience=builder", headers=admin)
    assert all(i["audience"] == "builder" for i in only_builders.json()["items"])


async def test_lead_needs_consent_and_valid_phone(client: AsyncClient) -> None:
    r = await client.post("/api/v1/leads", json={**LEAD, "consent": False}, headers=idem())
    assert r.status_code == 422
    r = await client.post("/api/v1/leads", json={**LEAD, "phone": "123"}, headers=idem())
    assert r.status_code == 422


async def test_lead_admin_only(client: AsyncClient) -> None:
    assert (await client.get("/api/v1/admin/leads")).status_code == 401


async def test_honeypot_not_saved(client: AsyncClient, admin: dict[str, str]) -> None:
    before = len((await client.get("/api/v1/admin/leads", headers=admin)).json()["items"])
    r = await client.post(
        "/api/v1/leads", json={**LEAD, "name": "Бот", "website": "http://spam"}, headers=idem()
    )
    assert r.status_code == 201
    items = (await client.get("/api/v1/admin/leads", headers=admin)).json()["items"]
    assert len(items) == before
    assert all(i["name"] != "Бот" for i in items)


async def test_lead_ip_limit(client: AsyncClient, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.setattr(get_settings(), "leads_per_ip_per_hour", 2)
    codes = [
        (await client.post("/api/v1/leads", json=LEAD, headers=idem())).status_code
        for _ in range(3)
    ]
    assert codes[-1] == 429
